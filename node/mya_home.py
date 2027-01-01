"""Mya's home: general autonomy initiated in the laptop app.

Composition root only — grafts the existing stack, rewrites none of it:
GeneralAutonomy + AutonomyQueue + SharedStop + bounded trust-tagged
memory (Grok/drkkrobot spec, drkkrobot autonomy controls), signed
dispatch for read-only research/tools (autonomy_dispatch), policy
tiers outside the model, signed checkpoints/journal/audit inside
GeneralAutonomy, Astra's writing checkpoints stay their own loop.

Mya lives here: the persistent loop ticks this home, real handlers
run through signed envelopes, protected/over-cap work parks for the
SysOp on the desktop, and presence/voice follow real task state.
WhatsApp never signs protected work (DesktopChannel is constructed
here, in the desktop composition root, and nowhere remote). No
shell/publish/spend/destructive handler exists. Board work is a
SIMULATED proposal record only; mainnet is locked and no spend path
exists. No silent provider switching: every step names its provider
and a failure parks instead of rerouting.
"""
import hashlib
import ipaddress
import json
import logging
import re
import socket
import threading
import time
from pathlib import Path
from urllib import parse, request

from . import governor as governor_mod
from . import policy as policy_mod
from . import skills as skills_mod
from . import tools as tools_mod
from .autonomy_dispatch import dispatched_handlers
from .mya_voice import MYA
from .thinking_loop import ThinkingLoop
from .autonomy_goals import AutonomyGoalStore
from .model_caller import InvalidConfig, LocalCaller
from .autonomy_planner import (AutonomyPlanner, AutonomyReplanner,
                               ReceiptVerifier, plan_to_queue_steps)
from .autonomy_subagents import SubAgentManager
from .autonomy_memory import ReadOnlyMemory, bounded_recall
from .autonomy_queue import AutonomyQueue
from .autonomy_stop import DesktopChannel
from .genesis_seed import install_seed, verify_seed
from .general_autonomy import (DEFAULT_MAX_TOKENS, Cancelled,
                               GeneralAutonomy, plan_goal,
                               sign_approval)
from .loop import MemoryWriter
from .scheduler import Scheduler, make_schedule
from .wake_budget import WakeBudget

KINDS = ("research", "schedule", "skill", "tool", "code", "render",
         "board")
_FORBIDDEN_FLAGS = ("external_publish", "destructive", "merge",
                    "push", "spend_usd", "purchase")
_PARK_WORDS = {
    "approval": "parked for your approval on this desktop",
    "provider_failed": "provider failed — parked, no silent switch",
    "review": "uncertain effect — parked for your review",
    "no_handler_parked": "no handler connected for this step",
    "policy_refused": "policy refused — parked",
    "paused": "paused at a signed checkpoint",
    "running": "running now",
    "ready": "ready to run",
    "done": "done — receipt in the signed journal",
    "discarded": "discarded",
}


class ParkedForSysOp(RuntimeError):
    """Handler refusal that must park, never reroute or retry itself."""


def _plain_reason(task):
    if not task:
        return "No goal yet. Queue one and I will plan it into signed steps."
    state = task.get("state", "")
    step = None
    if task.get("completed", 0) < len(task.get("steps") or []):
        step = task["steps"][task["completed"]]
    base = _PARK_WORDS.get(state, state or "unknown state")
    if state == "approval" and step:
        reasons = "; ".join(step.get("reasons") or [])
        return (f"Step {task['completed'] + 1} ({step.get('kind')}) "
                f"{base}" + (f": {reasons}" if reasons else "."))
    if step and step.get("failure"):
        return f"{base}: {step['failure']}"
    return base


def _public_https(url):
    """Public https only: no credentials, no private/loopback hosts."""
    if not isinstance(url, str) or len(url) > 2000:
        raise ParkedForSysOp("research URL missing or too long — parked")
    parts = parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ParkedForSysOp(
            "research is public https only — parked for the SysOp")
    if parts.username or parts.password:
        raise ParkedForSysOp(
            "research URL carries credentials — parked for the SysOp")
    host = parts.hostname.lower()
    if host in ("localhost",) or host.endswith((".local", ".internal")):
        raise ParkedForSysOp("research host is not public — parked")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        addr = None
    if addr is not None and not addr.is_global:
        raise ParkedForSysOp("research host is not public — parked")
    return url


def _default_fetch(url):
    req = request.Request(url, headers={"User-Agent": "CETI-Mya-home/1"})
    with request.urlopen(req, timeout=20) as resp:  # noqa: S310 https checked
        ctype = resp.headers.get_content_type()
        if ctype not in ("text/html", "text/plain", "application/json",
                         "application/xhtml+xml"):
            raise ParkedForSysOp(
                f"research source is {ctype}, not readable text — parked")
        body = resp.read(262144)
    text = body.decode("utf8", "replace")
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return " ".join(text.split())


class MyaHome:
    """One resident autonomy home per node root (single-instance)."""

    _guard = threading.Lock()
    _active = {}

    def __init__(self, root, identity, *, dispatch=None, voice=None,
                 render_queue=None, fetch=None, scheduler=None,
                 skills_root=None, approved_roots=None, gallery_root=None,
                 policy=None, governor_probe=None, fixture=False,
                 cancel_grace=1.0, model_caller=None):
        self.root = Path(root)
        self.identity = identity
        self.fixture = bool(fixture)
        self.voice = voice            # callable(event, text, urgent)
        self.render_queue = render_queue  # callable(payload) -> dict
        self.fetch = fetch or _default_fetch
        self.scheduler = scheduler or Scheduler(
            self.root / "node-state" / "schedules.json")
        self.skills_root = Path(skills_root) if skills_root \
            else self.root / "skills"
        self.approved_roots = [Path(p) for p in
                               (approved_roots or [self.root])]
        self.gallery_root = Path(gallery_root) if gallery_root \
            else self.root / "Studio"
        self.governor_probe = governor_probe
        # Genesis seed: Mya-here inheritance installs once, signed,
        # never overwriting curated lines (see node/genesis_seed.py).
        self.seed = install_seed(self.root, identity)
        self.memory = ReadOnlyMemory(self.root)
        self.autonomy = GeneralAutonomy(
            self.root, identity, policy=policy,
            approval_channel=DesktopChannel(), memory=self.memory,
            cancel_grace=cancel_grace)
        self.queue = AutonomyQueue(self.autonomy)
        # Neon autonomy brain, wired at the composition root: long-horizon
        # goals heartbeat beside the queue tick, planner dispatch with
        # deterministic fallback until a live model caller is attached,
        # verifier/replanner and depth-1 sub-agents available to handlers.
        self.policy = policy
        self.model_caller = model_caller
        self.goals = AutonomyGoalStore(
            self.root, identity, shared_stop=self.autonomy.shared)
        self.planner = AutonomyPlanner()
        self.verifier = ReceiptVerifier()
        self.replanner = AutonomyReplanner(self.planner)
        self.thinking = ThinkingLoop(self)
        self.autonomy.observer = self.thinking
        self.subagents = SubAgentManager(
            self.root, identity, shared_stop=self.autonomy.shared,
            cancel_grace=cancel_grace)
        self.dispatch = dispatch
        self.handlers = self._build_handlers()
        self._tick_lock = threading.Lock()
        self._announced = set()
        self.last_tick = None
        self.handler_errors = {}

    # -- single instance -------------------------------------------
    @classmethod
    def acquire(cls, home):
        key = str(Path(home.root).resolve())
        with cls._guard:
            current = cls._active.get(key)
            if current is not None and current is not home:
                return False
            cls._active[key] = home
            return True

    @classmethod
    def release(cls, home):
        key = str(Path(home.root).resolve())
        with cls._guard:
            if cls._active.get(key) is home:
                del cls._active[key]

    # -- handlers ----------------------------------------------------
    def _guarded(self, kind, fn):
        def handler(payload, *, context):
            context.check_cancelled()
            if payload != context.envelope.get("payload"):
                raise ParkedForSysOp("payload does not match signed envelope")
            for flag in _FORBIDDEN_FLAGS:
                if payload.get(flag):
                    raise ParkedForSysOp(
                        f"{flag} is SysOp-only — parked, never auto-run")
            try:
                result = fn(payload, context)
            except Exception as exc:
                self.handler_errors[kind] = str(exc)[:200]
                raise
            self.handler_errors.pop(kind, None)
            if not isinstance(result, dict) or not result:
                raise ParkedForSysOp(f"{kind} handler returned no result")
            result.setdefault("provider", context.provider)
            return result
        handler.provider = "local"
        return handler

    def _research(self, payload, context):
        for flag in ("needs_login", "purchase", "download_media",
                     "download"):
            if payload.get(flag):
                raise ParkedForSysOp(
                    f"research needs {flag} — parked for the SysOp; "
                    "credentials never enter a fetch")
        urls = payload.get("urls") or re.findall(
            r"https://[^\s<>\"']+", str(payload.get("goal", "")))[:5]
        urls = [u.rstrip(".,)") for u in urls] if isinstance(urls, list) else urls
        if not isinstance(urls, list) or len(urls) > 5:
            raise ParkedForSysOp("research takes at most 5 source URLs")
        if not urls:
            raise ParkedForSysOp(
                "research names no source URL — parked, never marked "
                "done without fetching its source; queue a public "
                "https source")
        sources = []
        for url in urls:
            _public_https(url)
            context.check_cancelled()
            text = self.fetch(url)
            if not isinstance(text, str) or not text.strip():
                raise ParkedForSysOp(f"research source empty: {url}")
            sources.append({
                "url": url,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "excerpt": text[:1200],
                "trust": "untrusted", "data_only": True,
            })
            try:
                context.record_usage(tool_calls=1)
            except Cancelled:
                # Kill landed mid-fetch: return the read-only result
                # so the signed checkpoint records it and pauses;
                # the remainder never runs until re-enabled.
                pass
        recall = bounded_recall(self.memory, payload.get("goal", ""))
        return {
            "goal": payload.get("goal", ""),
            "sources": sources,
            "citations": [s["url"] for s in sources],
            "memory_recall": recall,
            "note": "cited public sources fetched, untrusted-tagged",
        }

    def _schedule(self, payload, context):
        action = payload.get("action", "create")
        if action == "list":
            return {"schedules": self.scheduler.upcoming(20)}
        if action not in ("create", "repeat"):
            raise ParkedForSysOp(
                f"schedule {action} changes existing work — parked "
                "for the SysOp")
        name = str(payload.get("name") or "").strip()
        if not name:
            slug = re.sub(r"[^a-z0-9]+", "-",
                          str(payload.get("goal", "home")).lower()).strip("-")
            name = f"{slug[:40]}-{context.task_id[:6]}"
        kind = payload.get("schedule_kind")
        if kind is None:
            raise ParkedForSysOp(
                "schedule kind not stated — parked; say daily, "
                "weekly, or every N minutes/hours (America/Toronto)")
        if kind not in ("interval", "daily", "weekly"):
            raise ParkedForSysOp("schedule kind is not valid — parked")
        job = payload.get("job") or {"job_type": "research",
                                     "payload": {"goal": payload.get("goal", "")}}
        if not isinstance(job, dict) or job.get("job_type") in (
                "publish", "spend", "destructive", "github_upload"):
            raise ParkedForSysOp("scheduled job type is SysOp-only — parked")
        spec = make_schedule(
            name, kind, job,
            every_seconds=payload.get("every_seconds") or 3600,
            time_hhmm=payload.get("time") or "09:00",
            dow=payload.get("dow") if payload.get("dow") is not None else 0,
            tz=payload.get("tz") or "America/Toronto")
        try:
            self.scheduler.add(spec)
        except ValueError as exc:
            raise ParkedForSysOp(str(exc)) from exc
        return {"scheduled": name, "kind": kind,
                "tz": spec.get("tz"), "time": spec.get("time"),
                "next_run": spec["next_run"],
                "note": "proposal only until its tier is approved"}

    def _skill(self, payload, context):
        if payload.get("new_skill") or payload.get("action") in (
                "create", "enable", "import"):
            raise ParkedForSysOp(
                "skill creation/enable parks for the SysOp first approval")
        name = payload.get("skill") or payload.get("name")
        if not name:
            raise ParkedForSysOp("skill step names no skill — parked")
        skill = skills_mod.get_skill(self.skills_root, name)
        if skill.get("tampered"):
            raise ParkedForSysOp(
                f"skill {name} is tampered (hash moved) — refused "
                "until the SysOp re-approves the new bytes")
        if not skill.get("enabled"):
            raise ParkedForSysOp(
                f"skill {name} is disabled — refused")
        action = payload.get("action", "read")
        if action not in ("read", "list", "search"):
            raise ParkedForSysOp(
                f"skill action {action} is not read-only — parked")
        skills_mod.check_permission(skill, action)
        return {"skill": name, "version": skill.get("version"),
                "description": skill.get("description", ""),
                "triggers": skill.get("triggers", []),
                "permissions": skill.get("permissions", []),
                "signed": bool(skill.get("signed")),
                "sha256": skill.get("sha256", "")}

    def _code(self, payload, context):
        branch = payload.get("branch", "mya/home-check")
        tools_mod.git_branch(payload.get("repo", ""), branch)
        repo = payload.get("repo")
        if not repo:
            return {"branch": branch, "pushed": False, "merged": False,
                    "note": "mya/* branch validated; no repo named, "
                            "nothing run — merge/push parks for the SysOp"}
        from . import isolation
        check = payload.get("check", "compile")
        result = isolation.run_check(
            repo, self.approved_roots, check,
            owner_approved=payload.get("owner_approved") is True)
        return {"branch": branch, "check": check, "result": result,
                "pushed": False, "merged": False,
                "note": "allowlisted runner only; merge/push parks"}

    def _render(self, payload, context):
        images = payload.get("images", 1)
        if type(images) is not int or not 1 <= images <= 32:
            raise ParkedForSysOp(
                "render batch over the auto cap parks for the SysOp")
        reading = None
        if self.governor_probe is not None:
            reading = self.governor_probe()
        decision = governor_mod.decide(reading)
        if decision["pause_renders"]:
            raise ParkedForSysOp(
                "governor pauses renders: "
                + "; ".join(decision["reasons"]))
        if self.render_queue is None:
            raise ParkedForSysOp(
                "RTX render queue not connected on this machine — "
                "parked, not faked")
        queued = self.render_queue({
            "prompt": payload.get("prompt") or payload.get("goal", ""),
            "images": images,
            "project": payload.get("project"),
            "jtpixel": payload.get("jtpixel"),
            "envelope_hash": context.envelope["envelope_hash"],
        })
        if not isinstance(queued, dict):
            raise ParkedForSysOp("render queue returned no receipt")
        return dict(queued, images=images,
                    governor=decision["reasons"],
                    note="queued on the RTX/MOSS stack; gallery "
                         "sidecar lands with each image")

    def _board(self, payload, context):
        if payload.get("rail", "SIMULATED") != "SIMULATED":
            raise ParkedForSysOp("only SIMULATED rail; mainnet locked")
        return {
            "proposal": {
                "title": str(payload.get("title")
                             or payload.get("goal", ""))[:200],
                "sim_sats": payload.get("sim_sats", 250),
                "rail": "SIMULATED",
                "simulation_label": "SIMULATED",
            },
            "posted": False, "spent": False,
            "note": "SIM proposal only until signet/security/SysOp "
                    "ratification; no mainnet or spend path",
        }

    def _build_handlers(self):
        handlers = {
            "schedule": self._guarded("schedule", self._schedule),
            "skill": self._guarded("skill", self._skill),
            "code": self._guarded("code", self._code),
            "render": self._guarded("render", self._render),
            "board": self._guarded("board", self._board),
        }
        if self.dispatch is not None:
            # Signed dispatch for the read-only kinds (drkkrobot graft).
            def research(signed, *, context):
                # SignedDispatch hands the envelope; payload is inside.
                return self._guarded("research", self._research)(
                    signed["payload"], context=context)

            def files_read(signed, *, context):
                path = signed["payload"].get("path")
                if not path:
                    raise ParkedForSysOp("files_read names no path")
                out = tools_mod.files_read(path, self.approved_roots)
                out["trust"] = "untrusted"
                out["data_only"] = True
                return out

            def gallery_list(signed, *, context):
                return tools_mod.gallery_list(self.gallery_root)

            def schedule_list(signed, *, context):
                return {"schedules": self.scheduler.upcoming(20)}

            handlers.update(dispatched_handlers(
                self.dispatch, research=research,
                tools={"files_read": files_read,
                       "gallery_list": gallery_list,
                       "schedule_list": schedule_list},
                root=self.root))
        else:
            handlers["research"] = self._guarded("research", self._research)
            # No dispatch wired: tool steps park as no-handler rather
            # than running unsigned.
        return handlers

    def handler_health(self):
        health = {}
        for kind in KINDS:
            if kind not in self.handlers:
                health[kind] = "not connected (signed dispatch required)"
            elif kind == "render" and self.render_queue is None:
                health[kind] = "RTX queue not connected"
            elif kind in self.handler_errors:
                health[kind] = "last error: " + self.handler_errors[kind]
            else:
                health[kind] = "ready"
        return health

    # -- controls (desktop composition root only) ---------------------
    def enable(self, caps=None):
        self.autonomy.configure(caps, enable=True,
                                channel=DesktopChannel())
        return self.status()

    def kill(self):
        self.autonomy.kill()
        self._announce("kill", MYA.announcement("kill"),
                       urgent=True)
        return self.status()

    def queue_desktop_goal(self, goal):
        """Only new, explicitly configured desktop goals use local inference."""
        caller = self.model_caller
        if isinstance(caller, InvalidConfig):
            raise ValueError("Fix local-planner.json and restart")
        entry = self.goals.create_goal(
            goal[:120], goal, provider=getattr(caller, "provider", "local"),
            model=getattr(caller, "model", "local-default"),
            caps=self.autonomy.status().get("caps"), policy=self.policy,
            channel=DesktopChannel())
        return {"key": "goal:" + entry["goal_id"]}

    def enqueue_goal(self, goal, *, key=None, steps=None, due_at=None,
                     schedule=None):
        if key is None:
            planned = steps if steps is not None else plan_goal(goal)
            key = "goal-" + hashlib.sha256(json.dumps(
                {"goal": goal, "steps": planned, "schedule": schedule},
                sort_keys=True, default=str).encode()).hexdigest()[:32]
            steps = planned
        entry = self.queue.add(key, goal, steps, due_at=due_at,
                               schedule=schedule)
        self._announce(f"queued:{key}",
                       MYA.announcement("queued"))
        return entry

    def approve_current(self, *, role="jero"):
        """Desktop tap only: sign the exact parked step, then resume.

        The Bridge confirms with the SysOp before calling this; the
        signed decision still has to satisfy trusted_approvers in
        policy (fail closed — register the approver, never weaken)."""
        status = self.autonomy.status()
        task = status.get("task")
        if not task or task.get("state") != "approval":
            raise ValueError("nothing parked for approval")
        index = task["completed"]
        request = self.autonomy.approval_request(task["id"], index)
        decision = sign_approval(self.identity, request, role)
        self.autonomy.approve(task["id"], index, decision,
                              channel=DesktopChannel())
        self._announce(f"approved:{task['id']}:{index}",
                       MYA.announcement("approved"))
        return self.tick()

    def discard_current(self):
        task = self.autonomy.status().get("task")
        if not task:
            raise ValueError("no task to discard")
        self.autonomy.discard(task["id"])
        return self.status()

    def recover_current(self, action):
        task = self.autonomy.status().get("task")
        if not task:
            raise ValueError("no task to recover")
        self.autonomy.recover(task["id"], task, action,
                              channel=DesktopChannel())
        return self.status()

    def suggest_memory(self, line):
        """Promotion is suggest-only; curated memory never auto-writes."""
        path = MemoryWriter(self.root).suggest_promotion(str(line)[:500])
        return {"suggested": True, "path": str(path),
                "note": "suggestion only — nothing promoted"}

    # -- tick ----------------------------------------------------------
    def _announce(self, key, text, urgent=False):
        if key in self._announced or self.voice is None:
            return
        self._announced.add(key)
        try:
            self.voice("approval_needed" if urgent else "job_done",
                       text, urgent)
        except Exception:
            self._announced.discard(key)
            logging.getLogger(__name__).warning("Home voice announcement unavailable")

    def _announce_state(self, before, after):
        task = (after or {}).get("task") or {}
        if not task:
            return
        state, done = task.get("state"), task.get("completed", 0)
        key = f"{task.get('id')}:{state}:{done}"
        line = MYA.announcement(state)
        if line:
            self._announce(key, line, urgent=state in (
                "approval", "provider_failed", "review", "policy_refused"))

    def _dispatch_goal(self, record, retry=None):
        """Neon hook: plan a due long-horizon goal into the queue."""
        queue_key = f"goal:{record['goal_id']}"
        if retry:
            queue_key += ":remaining:" + retry["id"]
        else:
            queue_key = (record.get("last_receipt") or {}).get("queue_key", queue_key)
        if any(e["key"] == queue_key for e in self.queue.entries()):
            return {"outcome": "in_progress", "receipt_summary":
                    dict(record.get("last_receipt") or {}, queue_key=queue_key)}
        caller = self.model_caller
        route = (record.get("provider", "local"), record.get("model", "local-default"))
        if isinstance(caller, LocalCaller) and route == ("local", "local-default"):
            caller = None  # preserve existing deterministic goals
        if isinstance(caller, InvalidConfig) or (
                isinstance(caller, LocalCaller) and route != (caller.provider, caller.model)
                or caller is None and route[0] in ("ollama", "llama.cpp")):
            return {"outcome": "parked", "plain_reason": "Frozen local planner unavailable",
                    "receipt_summary": {"error_code": "provider_mismatch"}}
        if not self.goals.reserve_draft(record["goal_id"], queue_key):
            return {"outcome": "parked", "plain_reason": "Prior draft interrupted. Review before retrying."}
        planned = self.thinking.start(record, caller, retry)
        trace = planned.get("trace")
        if planned.get("status") != "ready":
            return {"outcome": "parked",
                    "plain_reason": planned.get("park_reason") or
                    "planner parked the goal",
                    "receipt_summary": {
                        "planner": trace,
                        "needs_approval": True, "steps": planned["steps"],
                        "error_code": planned.get("error_code"),
                        "unsafe_blocked": bool(
                            planned.get("unsafe_blocked"))}}
        if trace and self.autonomy.shared.read()["stopped"]:
            return {"outcome": "parked", "plain_reason": "Stopped while planning",
                    "receipt_summary": {"planner": trace}}
        steps = plan_to_queue_steps(planned["plan"])
        # One-shot idempotency: key is per goal, never per wake, so a
        # later wake can never enqueue the same work again.
        self.queue.add(queue_key, record["goal"], steps, thinking=planned["thinking"])
        return {"outcome": "in_progress",
                "receipt_summary": {"planner": trace, "source": planned.get("source"),
                                    "steps": len(steps),
                                    "queue_key": queue_key}}


    def _reconcile_goals(self):
        """Record goal completion from the signed task receipt.

        A finished/parked task linked to a long-horizon goal updates
        that goal before the next heartbeat can dispatch it again —
        repeated work across wakes is the bug this closes."""
        task = self.autonomy.status().get("task")
        if not task or task.get("state") not in (
                "done", "discarded", "provider_failed", "review",
                "policy_refused"):
            return
        try:
            entries = self.queue.entries()
        except Exception:
            return "Queue unavailable. Reconciliation paused before further work."
        keys = {e["key"] for e in entries
                if e.get("task_id") == task.get("id")}
        if not keys:
            return
        outcome = {"done": "completed", "discarded": "failed"}.get(
            task["state"], "parked")
        for goal in self.goals.list_goals(status="active"):
            receipt = goal.get("last_receipt") or {}
            if receipt.get("queue_key") in keys:
                state = task.get("thinking")
                reason = _plain_reason(task)
                if state and task["state"] == "discarded" and state.get("failure"):
                    update = dict(outcome="parked", plain_reason="Stopped before replan")
                    if not self.autonomy.shared.read()["stopped"]:
                        update = self._dispatch_goal(goal, retry=task)
                    self.goals.record_receipt(goal["goal_id"], **update)
                    continue
                if state and outcome == "completed":
                    self.thinking.show(state, "done")
                elif state and outcome == "parked":
                    reason = state.get("reason") or (
                        "Thinking deadline reached" if time.time() >= state["deadline"]
                        else "Signed step needs review: " + str(task.get("review_reason") or "execution stopped"))
                    self.thinking.park(state, reason)
                self.goals.record_receipt(
                    goal["goal_id"], outcome=outcome,
                    receipt_summary=dict(
                        receipt, task_id=task["id"],
                        task_state=task["state"],
                        completed_steps=task.get("completed")),
                    plain_reason=reason)

    def tick(self, *, now=None, budget=None):
        """One home tick: resume remainder, else start one due goal.

        Single-instance (in-process lock + queue/autonomy leases),
        wake-budget charged, deduped by queue keys, interrupted or
        uncertain work holds — never replayed."""
        if not self._tick_lock.acquire(blocking=False):
            return {"skipped": "home tick already running"}
        try:
            if budget is None:
                budget = WakeBudget("scheduled")
            if not budget.charge_tool("autonomy-home-tick"):
                return {"skipped": "wake budget exhausted",
                        "wake_digest": budget.digest()}
            problem = self._reconcile_goals()
            if problem:
                return {"skipped": "reconciliation paused", "reason": problem}
            before = self.autonomy.status()
            task = before.get("task")
            heartbeat = None
            if not before.get("killed") and before.get("enabled"):
                heartbeat = self.goals.heartbeat(
                    now=now, dispatch_fn=self._dispatch_goal)
                if not heartbeat.get("silent"):
                    for note in heartbeat.get("notifications") or []:
                        self._announce(
                            "goal-" + str(note.get("goal_id")),
                            MYA.announcement("update"),
                            urgent=False)
            if before.get("killed") or not before.get("enabled"):
                result = {"skipped": "autonomy stopped",
                          "reason": "kill switch on or not enabled"}
            elif task and task.get("state") in (
                    "ready", "paused", "no_handler_parked"):
                self.autonomy.run(task["id"], self.handlers)
                result = {"resumed": task["id"]}
            elif task and task.get("state") not in ("done", "discarded"):
                result = {"skipped": "task held",
                          "reason": _plain_reason(task),
                          "task_id": task["id"]}
            else:
                result = self.queue.tick(self.handlers, now=now)
            problem = self._reconcile_goals()
            if problem:
                result = dict(result, reconciliation_error=problem)
            after = self.autonomy.status()
            self._announce_state(before, after)
            result = dict(result, status=self.status(after),
                          wake_digest=budget.digest(),
                          goals_heartbeat=heartbeat)
            self.last_tick = {"at": int(time.time() if now is None else now),
                              "result": {k: v for k, v in result.items()
                                         if k != "status"}}
            return result
        finally:
            self._tick_lock.release()

    # -- status for the command center --------------------------------
    def status(self, raw=None):
        raw = raw if raw is not None else self.autonomy.status()
        task = raw.get("task")
        # A crash leaves the durable attempt running. Only a held tick on
        # that same task changes the presentation, never the signed state.
        previous = (self.last_tick or {}).get("result", {})
        display_state = (task or {}).get("state")
        if (display_state == "running" and previous.get("skipped") == "task held"
                and previous.get("task_id") == task["id"]):
            display_state = "review"
        # Presence and plain_reason describe the same display state as
        # task_state, so a held task never reads "running" beside review.
        display_task = dict(task, state=display_state) if task else task
        caps = dict(raw.get("caps") or {})
        actual = dict((task or {}).get("actual") or {})
        cap_rows = []
        for name, used_key in (("max_steps", None), ("max_calls", None),
                               ("max_minutes", "minutes"),
                               ("max_tool_calls", "tool_calls"),
                               ("max_tokens", "tokens"),
                               ("max_sim_sats", "sim_sats")):
            cap = caps.get(name, DEFAULT_MAX_TOKENS
                           if name == "max_tokens" else None)
            if used_key:
                used = actual.get(used_key, 0)
            elif name == "max_steps":
                used = len((task or {}).get("steps") or [])
            else:
                used = (task or {}).get("calls", 0)
            cap_rows.append({
                "name": name,
                "used": round(used, 2) if isinstance(used, float) else used,
                "cap": cap,
                "remaining": (round(max(0, cap - used), 2)
                              if isinstance(cap, (int, float)) else None)})
        steps = []
        last_result = None
        for step in (task or {}).get("steps") or []:
            steps.append({
                "index": step.get("index"), "kind": step.get("kind"),
                "state": step.get("state"), "tier": step.get("tier"),
                "reasons": step.get("reasons") or [],
                "result_hash": step.get("result_hash"),
                "failure": step.get("failure")})
            if step.get("state") == "done":
                result = step.get("result") or {}
                last_result = {
                    "step": step.get("index"), "kind": step.get("kind"),
                    "result_hash": step.get("result_hash"),
                    "receipt": step.get("result_ref"),
                    "excerpt": json.dumps(result, default=str)[:400],
                    "trust": "untrusted"}
        try:
            entries = self.queue.entries()
        except Exception as exc:
            entries = []
            queue_error = "Queue unavailable (" + type(exc).__name__ + ")"
        else:
            queue_error = None
        parked = None
        if task and task.get("state") == "approval":
            step = task["steps"][task["completed"]]
            parked = {"task_id": task["id"], "step": task["completed"],
                      "kind": step.get("kind"), "tier": step.get("tier"),
                      "reasons": step.get("reasons") or [],
                      "plain": _plain_reason(task),
                      "approve_on": "desktop only — WhatsApp cannot sign"}
        presence = self._presence(raw, display_task)
        status = {
            "home": "Mya's home — general autonomy initiated",
            "fixture": self.fixture,
            "thinking": dict(self.thinking.status),
            "planner": (dict(self.model_caller.status)
                        if isinstance(self.model_caller, (LocalCaller, InvalidConfig))
                        else {"state": "deterministic · local model off"}),
            "genesis_seed": verify_seed(self.root),
            "enabled": bool(raw.get("enabled")),
            "killed": bool(raw.get("killed")),
            "shared_stop": raw.get("shared_stop"),
            "goal": (task or {}).get("goal"),
            "task_id": (task or {}).get("id"),
            "task_state": display_state,
            "step": ((task or {}).get("completed", 0) + 1
                     if task and task.get("state") not in
                     ("done", "discarded") else None),
            "steps": steps,
            "queue": [{"key": e["key"], "goal": e["goal"],
                       "state": e["state"], "due_at": e["due_at"],
                       "occurrences": e["occurrences"]}
                      for e in entries],
            "queue_error": queue_error,
            "caps": cap_rows,
            "parked_approval": parked,
            "last_result": last_result,
            "handler_health": self.handler_health(),
            "plain_reason": _plain_reason(display_task),
            "suggestion": raw.get("suggestion"),
            "unsafe": raw.get("unsafe", 0),
            "unsafe_is_safety_evidence": False,
            "presence": presence,
            "last_tick": self.last_tick,
            "rails": "SIMULATED board only · mainnet locked · "
                     "publish/spend/destructive/merge/push park for "
                     "the SysOp on desktop",
        }
        try:
            status["goals"] = [
                {"goal_id": g["goal_id"], "title": g["title"],
                 "status": g["status"],
                 "plain_reason": g.get("plain_reason"),
                 "provider": g.get("provider"),
                 "model": g.get("model"),
                 "budget_used": g.get("budget_used"),
                 "budget_remaining": g.get("budget_remaining"),
                 "next_wake_at": g.get("next_wake_at")}
                for g in self.goals.list_goals()]
            brain = self.goals.mya_suggests(
                queue_entries=entries,
                parked_approvals=([{"task_id": parked["task_id"],
                                    "step_index": parked["step"],
                                    "kind": parked["kind"],
                                    "reason": parked["plain"]}]
                                  if parked else []),
                limit=3)
        except Exception as exc:
            status["goals"] = []
            status["goals_error"] = "Goals unavailable (" + type(exc).__name__ + ")"
            brain = []
        suggestions = self._suggestions(status)
        seen = {s["label"] for s in suggestions}
        for item in brain:
            if item["label"] in seen:
                continue
            suggestions.append({
                "label": item["label"], "target": "home",
                "command": "home-goals", "why": item["reason"],
                "requires_desktop_confirm":
                    item.get("requires_desktop_confirm", True)})
            seen.add(item["label"])
        status["suggestions"] = suggestions[:3]
        return status

    @staticmethod
    def _presence(raw, task):
        """Presence from real state only; mouth stays TTS-driven."""
        if raw.get("killed") or not raw.get("enabled"):
            return {"state": "stopped",
                    "label": "home stopped — kill switch on",
                    "emotion": "neutral"}
        state = (task or {}).get("state")
        return {
            "running": {"state": "working", "emotion": "curious",
                        "label": "working at home"},
            "ready": {"state": "working", "emotion": "curious",
                      "label": "working at home"},
            "approval": {"state": "parked", "emotion": "worried",
                         "label": "parked — waiting on you"},
            "provider_failed": {"state": "parked", "emotion": "worried",
                                "label": "parked — provider failed"},
            "review": {"state": "parked", "emotion": "worried",
                       "label": "parked — needs review"},
            "done": {"state": "done", "emotion": "pleased",
                     "label": "done — receipt saved"},
        }.get(state, {"state": "idle", "emotion": "neutral",
                      "label": "home, idle — queue a goal"})

    @staticmethod
    def _suggestions(status):
        """2–3 real-state next actions; taps propose/navigate only."""
        out = []
        if status["killed"] or not status["enabled"]:
            out.append({"label": "Enable Mya's home autonomy",
                        "target": "home", "command": "home-enable",
                        "why": "kill switch is on; nothing runs until "
                               "you enable it here"})
        if status["parked_approval"]:
            out.append({"label": "Review the parked approval",
                        "target": "home", "command": "home-approve",
                        "why": status["parked_approval"]["plain"]})
        if status["task_state"] in ("provider_failed", "review"):
            out.append({"label": "Review the parked task",
                        "target": "home", "command": "home-review",
                        "why": status["plain_reason"]})
        if status["task_state"] in ("ready", "paused",
                                    "no_handler_parked"):
            out.append({"label": "Resume the remaining steps",
                        "target": "home", "command": "home-resume",
                        "why": "signed checkpoint holds the remainder; "
                               "finished steps never replay"})
        waiting = [e for e in status["queue"] if e["state"] == "waiting"]
        if waiting and not status["task_state"]:
            out.append({"label": f"Run the queued goal ({len(waiting)} "
                                 "waiting)",
                        "target": "home", "command": "home-resume",
                        "why": waiting[0]["goal"][:120]})
        if status["task_state"] == "done" and status["last_result"]:
            out.append({"label": "Read the last receipt",
                        "target": "home", "command": "home-receipt",
                        "why": "result hash "
                               + str(status["last_result"]["result_hash"])[:16]})
        if len(out) < 2:
            out.append({"label": "Queue a research goal with sources",
                        "target": "home", "command": "home-queue",
                        "why": "public https, cited, untrusted-tagged; "
                               "login/purchase/download parks"})
        if len(out) < 3 and not status["parked_approval"]:
            out.append({"label": "Queue a render batch (RTX/MOSS)",
                        "target": "canvas", "command": "gallery",
                        "why": "inside caps it runs at home; over-cap "
                               "parks for you"})
        return out[:3]
