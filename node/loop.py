"""Persistent loop wiring (0.9.7): the resident agent wakes herself.

Station's queue loop executes queued work; this loop is the timer
that makes Mya persistent rather than reactive:

  tick -> heartbeat write (default 30m, quiet unless material)
       -> scheduler tick: due schedules become signed proposals
          through policy tiers (never self-approved when protected)
       -> harness wake (AGENT/MEMORY/HEARTBEAT loaded, plan
          templates propose signed jobs)
       -> proactive notify on material changes only
       -> daily memory note append

Everything consequential still goes through SignedDispatch / policy
tiers outside the model. Dry-run ticks mutate nothing: no heartbeat
write, no scheduler advance, no proposals, no memory append, no
notify. Single-instance guard prevents two loops in one process;
the desktop/worker single-instance lock covers cross-process.
"""

import logging
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import harness as harness_mod
from . import health_probes
from . import heartbeat as hb
from . import hardware
from . import policy as policy_mod
from .wake_budget import WakeBudget

DEFAULT_HEARTBEAT_INTERVAL = hb.DEFAULT_INTERVAL  # 1800s
MATERIAL_EVENTS = ("approval_needed", "job_done", "job_failed",
                   "job_review", "heartbeat_stale", "schedule_fired",
                   "heartbeat_material")


class Notifier:
    """Material-only proactive notify: voice + WhatsApp if paired.

    Dedupe by key, rate-limited (min gap + hourly cap), mute is
    respected by the voice queue itself. WhatsApp callback returns
    a truthy label only when actually paired/sent; otherwise the
    event records whatsapp="not paired" honestly.
    """

    def __init__(self, voice=None, whatsapp=None, min_gap=60,
                 max_per_hour=12, clock=time.time, *, quiet_hours=None, history_path=None):
        self.quiet_hours = quiet_hours
        self.history_path = history_path
        self._marker = Path(str(history_path) + ".stop") if history_path else None
        self._stopped = False
        self.warning = ""
        self._notice_lock = threading.Lock()
        self.voice = voice            # callable(event, text)
        self.whatsapp = whatsapp      # callable(text) -> label/None
        self.min_gap = min_gap
        self.max_per_hour = max_per_hour
        self.clock = clock
        self._seen = {}
        self._sent_at = []
        self.history = []

    def stopped(self):
        if self._stopped:
            return True
        if self._marker is not None:
            try:
                self._marker.lstat()
                return True
            except FileNotFoundError:
                pass
            except OSError:
                self.warning = "Cannot check stop switch. Review urgent jobs in Home."
                return True
        return False

    def set_stopped(self, value):
        if type(value) is not bool:
            raise ValueError("Choose stop or resume")
        with self._notice_lock:
            if value:
                self._stopped = True
            if self._marker is not None:
                if value:
                    self._marker.parent.mkdir(parents=True, exist_ok=True)
                    self._marker.touch(exist_ok=True)
                else:
                    self._marker.unlink(missing_ok=True)
            self._stopped = value

    def _reserve_local(self, key, now):
        self._seen = {k: t for k, t in self._seen.items() if now - t < 86400}
        if key in self._seen:
            return "duplicate"
        self._sent_at = [t for t in self._sent_at if now - t < 3600]
        if self._sent_at and now - self._sent_at[-1] < self.min_gap:
            return "rate limited (gap)"
        if len(self._sent_at) >= self.max_per_hour:
            return "rate limited (hourly)"
        self._seen[key] = now
        self._sent_at.append(now)

    def notify(self, event, text, key=None, now=None):
        from .notice_window import quiet, reserve, release
        if event not in MATERIAL_EVENTS:
            return {"sent": False, "reason": "not material"}
        now = self.clock() if now is None else now
        key = key or f"{event}:{text}"
        urgent = event in ("approval_needed", "job_failed", "job_review")
        record = {"event": event, "text": text, "at": now,
                  "voice": False, "whatsapp": "not paired"}
        if not urgent and quiet(now, self.quiet_hours):
            return {"sent": False, "reason": "quiet hours"}
        with self._notice_lock:
            if self.stopped():
                return {"sent": False, "reason": "notices stopped"}
            persistent = self.history_path is not None
            if persistent:
                reason = reserve(self.history_path, key, now, self.min_gap, self.max_per_hour)
                if reason == "notice history unavailable" and urgent:
                    self.warning = "Notice storage unavailable. Check urgent jobs in Home."
                    record["storage_warning"] = self.warning
                    persistent = False
                elif reason:
                    return {"sent": False, "reason": reason}
            if not persistent:
                reason = self._reserve_local(key, now)
                if reason:
                    return {"sent": False, "reason": reason}

        handed_off = False
        if self.voice is not None and not self.stopped():
            try:
                result = self.voice(event, text)
                handed_off = (result.get("state") == "queued" if isinstance(result, dict)
                              else result is not False)
                record["voice"] = handed_off
            except Exception:
                record["voice_error"] = "voice unavailable"
        if self.whatsapp is not None and not self.stopped():
            try:
                label = self.whatsapp(text)
                if label:
                    record["whatsapp"] = label
                    handed_off = True
            except Exception:
                record["whatsapp"] = "bridge failed"
        with self._notice_lock:
            if not handed_off:
                record["reason"] = "no channel accepted notice"
                if urgent:
                    self.warning = "Urgent notice undelivered. Check approvals and jobs in Home."
                if persistent:
                    if not release(self.history_path, key, now):
                        self.warning = "Notice reservation could not be released. Check Home."
                elif self._seen.get(key) == now:
                    self._seen.pop(key)
                    self._sent_at.remove(now)
            record["sent"] = handed_off
            self.history.append(record)
            del self.history[:-100]
        return record



class MemoryWriter:
    """Daily notes append + promotion suggestions (never auto-rewrite
    curated MEMORY.md) + embedding idle queue."""

    def __init__(self, root, embed=None):
        self.root = Path(root)
        self.embed = embed  # callable(text) when embed server available

    def daily_path(self, now=None):
        day = datetime.fromtimestamp(
            time.time() if now is None else now,
            tz=timezone.utc).strftime("%Y-%m-%d")
        return self.root / "memory" / f"{day}.md"

    def append(self, line, now=None, source="system"):
        from . import trust
        if not trust.may_write_memory(source):
            # Untrusted content never writes memory directly
            # (poisoning guard); it may only be suggested to Jero.
            return self.suggest_promotion(
                f"[untrusted:{source}] {line}", now=now)
        path = self.daily_path(now)
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromtimestamp(
            time.time() if now is None else now,
            tz=timezone.utc).strftime("%H:%M UTC")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"- [{stamp}] {line}\n")
        self._embed_or_queue(line, now)
        return path

    def _embed_or_queue(self, line, now=None):
        if self.embed is not None:
            try:
                self.embed(line)
                return "embedded"
            except Exception:
                logging.getLogger(__name__).warning("Embedding failed. Queuing for later.")
        queue = self.root / "node-state" / "embed-queue.jsonl"
        queue.parent.mkdir(parents=True, exist_ok=True)
        with queue.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(
                {"text": line, "at": int(time.time() if now is None
                                         else now)}) + "\n")
        return "queued"

    def suggest_promotion(self, line, now=None):
        """Curated MEMORY.md is Jero-reviewed: suggestions only."""
        path = self.root / "memory" / "promotion-suggestions.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"- {line} (suggested, not promoted)\n")
        return path


def order_station_jobs(rows, chat_waiting=False):
    """Queue packing for Station rows: render batch first (one MOSS
    load), research/CPU backfill, chat preempts between images.

    rows: sqlite Row/dict with id/kind/due. Returns ordered ids.
    When chat is waiting, one render runs then chat preempts the
    batch tail (represented by caller checking between images);
    ordering keeps renders contiguous otherwise.
    """
    jobs = [{"id": r["id"],
             "kind": "render" if r["kind"] == "image" else "cpu"}
            for r in rows]
    if chat_waiting and jobs:
        jobs.append({"id": "chat", "kind": "chat"})
    packed = hardware.pack_queue(jobs)
    order = [i for i in packed["order"] if i != "chat"]
    return {"order": order, "rationale": packed["rationale"],
            "chat_preempts_between_images": bool(chat_waiting)}


class PersistentLoop:
    """Timer wiring: heartbeat + scheduler + harness + notify."""

    _guard = threading.Lock()
    _active = None

    def __init__(self, root, identity, transport, ledger=None,
                 scheduler=None, dispatch=None, notifier=None,
                 memory=None, heartbeat_interval=DEFAULT_HEARTBEAT_INTERVAL,
                 clock=time.time, state_provider=None,
                 health_provider=None, autonomy_home=None):
        self.root = Path(root)
        self.identity = identity
        self.transport = transport
        self.ledger = ledger
        self.scheduler = scheduler
        self.dispatch = dispatch      # SignedDispatch or None
        self.notifier = notifier or Notifier()
        self.memory = memory or MemoryWriter(self.root)
        self.heartbeat_interval = heartbeat_interval
        self.clock = clock
        self.state_provider = state_provider  # () -> {pending,queued}
        # () -> deep_health aggregate; None = honest unknowns +
        # sleep probe from the previous beat (never invented).
        self.health_provider = health_provider
        # Mya's home (general autonomy initiated): ticked from this
        # persistent loop with the same wake budget; None = not wired.
        self.autonomy_home = autonomy_home
        self._last_beat = None
        self._lock = threading.Lock()
        self.last_report = None
        self.ticks = 0
        self._last_tick = None

    @classmethod
    def acquire(cls, loop):
        with cls._guard:
            if cls._active is not None and cls._active is not loop:
                return False
            cls._active = loop
            return True

    @classmethod
    def release(cls, loop):
        with cls._guard:
            if cls._active is loop:
                cls._active = None

    def status(self, now=None):
        now = self.clock() if now is None else now
        record = hb.HeartbeatStore(
            self.root / "node-state" / "heartbeat.json").load()
        return {
            "loop": "wired",
            "ticks": self.ticks,
            "heartbeat_interval_s": self.heartbeat_interval,
            "heartbeat_label": hb.age_label(
                record, now=now, interval=self.heartbeat_interval),
            "heartbeat_stale": hb.is_stale(
                record, now=now, interval=self.heartbeat_interval),
            "next_schedule": (self.scheduler.upcoming(1)
                              if self.scheduler else []),
            "notify_history": len(self.notifier.history),
            "autonomy_home": (self.autonomy_home.status()
                              if self.autonomy_home is not None else None),
        }

    def _propose_due(self, due, now, dry_run, budget=None, shared_state=None):
        """Due schedules -> signed proposals via tiers. Protected
        tiers are proposed and left pending — never self-approved.
        Wake budget caps issuance: over cap, remaining due work
        waits for the next wake and the digest says why."""
        proposed = []
        for entry in due:
            from .autonomy_stop import SharedStop
            current_stop = SharedStop(self.root, self.identity)
            try:
                current = current_stop.read()
            except ValueError:
                break
            if current["stopped"] or (shared_state is not None
                                      and current["stops"] != shared_state["stops"]):
                break
            if budget is not None:
                if not budget.charge_retry(
                        f"sched:{entry['schedule']}:{int(now)}"):
                    break
                if not budget.charge_tool(
                        f"propose:{entry['schedule']}"):
                    break
            job = entry.get("job") or {}
            job_type = job.get("job_type", "custom")
            payload = dict(job.get("payload") or {})
            payload.setdefault("schedule", entry["schedule"])
            payload.setdefault("missed_collapsed", entry.get("missed", 1))
            cost = job.get("cost") or {}
            from . import envelope as envelope_mod
            envelope = envelope_mod.make_envelope(
                self.identity, job_type, payload, cost=cost, now=now)
            tier, _ = policy_mod.classify(
                envelope,
                getattr(self.dispatch, "policy", None)
                or policy_mod.DEFAULT_POLICY)
            if not dry_run:
                self.transport.put_proposal(envelope)
                if self.ledger is not None:
                    self.ledger.append(
                        "proposal", envelope["envelope_hash"],
                        {"job_type": job_type, "via": "scheduler",
                         "schedule": entry["schedule"], "tier": tier})
            proposed.append({"schedule": entry["schedule"],
                             "job_type": job_type, "tier": tier,
                             "hash": envelope["envelope_hash"][:12],
                             "pending_approval": tier != "auto"})
            if budget is not None:
                budget.stage_proposal()
            if not dry_run:
                self.notifier.notify(
                    "schedule_fired",
                    f"Schedule {entry['schedule']} fired"
                    + (f", {tier}-tier approval needed."
                       if tier != "auto" else "."),
                    key=f"sched:{entry['schedule']}:{int(now)}",
                    now=now)
        return proposed

    def tick(self, now=None, dry_run=False, goal=None, force_beat=False,
             budget=None, wake_kind="scheduled"):
        """One loop tick. Heartbeat only when interval elapsed
        (or forced); scheduler checked every tick."""
        if not self._lock.acquire(blocking=False):
            return {"skipped": "tick already running"}
        try:
            now = int(self.clock() if now is None else now)
            self.ticks += 1
            report = {"at": now, "dry_run": dry_run}
            # Wake budget (Grok round 4): hard caps + digest.
            # Caps are data, not authority — tiers unchanged.
            if budget is None:
                budget = WakeBudget(wake_kind, clock=self.clock)
            # Sleep/resume (Gemini #4): a long tick gap means the
            # laptop slept or stalled — force a fresh heartbeat and
            # say so, never report stale state as healthy.
            gap = None if self._last_tick is None else now - self._last_tick
            self._last_tick = now
            if gap is not None and gap > max(300, self.heartbeat_interval):
                report["resumed_after_gap_s"] = gap
                force_beat = True
            # Scheduler first so heartbeat counts include due work.
            due = []
            from .autonomy_stop import SharedStop
            shared_stop = SharedStop(self.root, self.identity)
            stopped = False
            try:
                shared_state = shared_stop.read()
                stopped = shared_state["stopped"]
            except ValueError:
                shared_state = None
                stopped = True  # fail closed
            if self.scheduler is not None and not stopped:
                due = (self.scheduler.peek_due(now=now) if dry_run
                       else self.scheduler.tick(now=now))
            report["due_schedules"] = due
            if stopped:
                report["autonomy_stopped"] = True
            report["proposed"] = self._propose_due(
                due, now, dry_run, budget=budget,
                shared_state=shared_state)
            # Mya's home tick: resume remainder / start one due goal.
            # Dry-run mutates nothing; a stopped home reports plainly.
            if self.autonomy_home is not None and not dry_run:
                try:
                    home_result = self.autonomy_home.tick(
                        now=now, budget=budget)
                    report["autonomy_home"] = {
                        k: v for k, v in home_result.items()
                        if k != "status"}
                    home_status = home_result.get("status") or {}
                    report["autonomy_home"]["task_state"] = \
                        home_status.get("task_state")
                    report["autonomy_home"]["plain_reason"] = \
                        home_status.get("plain_reason")
                except Exception as exc:  # home failure never kills loop
                    report["autonomy_home"] = {
                        "error": f"{type(exc).__name__}: {exc}"[:200]}
            beat_due = (force_beat or self._last_beat is None
                        or now - self._last_beat
                        >= self.heartbeat_interval)
            if beat_due:
                wake = harness_mod.run_once(
                    self.root, self.identity, self.transport,
                    ledger=self.ledger, goal=goal, scheduler=None,
                    desktop_queued=self.state_provider().get("queued", 0) if self.state_provider else 0,
                    dry_run=dry_run, now=now)
                # harness counted due=0 (scheduler handled above);
                # fold real due count into the record honestly.
                record = wake["heartbeat"]
                record["due"] = len(due)
                if due and record["status"] == "ok":
                    record["status"] = "attention"
                    record["attention"] = record["attention"] + [
                        f"{len(due)} schedule(s) due"]
                previous = hb.HeartbeatStore(
                    self.root / "node-state" / "heartbeat.json").load()
                # Deep health probes (Grok round 4): provider when
                # wired, else honest unknowns + sleep-gap probe
                # from the previous beat. Never invented healthy.
                if self.health_provider is not None:
                    health = self.health_provider()
                else:
                    health = health_probes.deep_health(
                        sleep=health_probes.sleep_probe(
                            last_beat_ts=(previous or {}).get("ts"),
                            now=now,
                            interval=self.heartbeat_interval),
                        whatsapp=health_probes.whatsapp_probe(
                            state_path=self.root / "node-state"
                            / "whatsapp.json"))
                record["probes"] = health["probes"]
                for line in health["attention"]:
                    if line not in record["attention"]:
                        record["attention"].append(line)
                if record["attention"]:
                    record["status"] = "attention"
                surface = hb.material_change(previous, record)
                if not dry_run:
                    hb.HeartbeatStore(
                        self.root / "node-state"
                        / "heartbeat.json").save(record)
                    self._last_beat = now
                report["heartbeat"] = record
                report["surface"] = surface
                report["wake_files"] = wake["wake_files"]
                report["planned"] = wake["planned"]
                if surface and not dry_run:
                    text = ("Heartbeat: "
                            + ("; ".join(record["attention"])
                               or record["status"]))
                    self.notifier.notify(
                        "heartbeat_material", text,
                        key=f"hb:{record['status']}:"
                        f"{','.join(record['attention'])}",
                        now=now)
                    self.memory.append(text, now=now)
                if record["pending"] and not dry_run:
                    self.notifier.notify(
                        "approval_needed",
                        f"{record['pending']} approval(s) pending.",
                        key=f"pending:{record['pending']}", now=now)
            else:
                report["heartbeat"] = None
                report["surface"] = False
            # Wake digest: always recorded, even on early budget
            # stop. Dry-run mutates nothing (report only).
            digest = budget.digest()
            digest["at"] = now
            report["wake_digest"] = digest
            if not dry_run:
                path = (self.root / "node-state"
                        / "wake-digests.jsonl")
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(digest, sort_keys=True) + "\n")
            self.last_report = report
            return report
        finally:
            self._lock.release()

    def job_outcome(self, job_id, state, note="", now=None):
        """Station calls this on done/failed/review transitions."""
        now = self.clock() if now is None else now
        event = {"done": "job_done", "failed": "job_failed",
                 "review": "job_review"}.get(state)
        if event is None:
            return {"sent": False, "reason": "not material"}
        text = f"Job {job_id} {state}" + (f": {note}" if note else ".")
        result = self.notifier.notify(
            event, text, key=f"job:{job_id}:{state}", now=now)
        self.memory.append(text, now=now)
        return result
