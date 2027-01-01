"""WhatsApp message handling for the linked-device bridge (0.5.1).

Trust model, unchanged from node/whatsapp.py and enforced here:
- Only Jero's paired number (self-chat) or an explicitly allowlisted
  number may command Mya. Strangers get silence by default.
- A message alone never signs. Queue/schedule become signed proposals
  from the laptop node identity; approve/reject become signed
  decisions ONLY if that identity is registered in policy
  trusted_approvers for the role (fail closed, plain reply otherwise).
- Protected (Jero-tier) approvals NEVER sign over WhatsApp
  (0.9.2, Astra #2; AGENT.md standing rule): approve/confirm leave
  them pending for explicit local owner review. Rejection is the
  safe direction and may sign from any trusted approver.
- Mya's own replies carry a marker and their ids are tracked, so the
  self-chat never loops.
"""

import re
import time
from collections import OrderedDict

from . import envelope as envelope_mod
from . import policy as policy_mod
from . import whatsapp

REPLY_MARKER = "Mya // "
CONFIRM_WINDOW_SECONDS = 600
_JID = re.compile(
    r"^\+?(\d{5,15})(?::\d+)?@(?:s\.whatsapp\.net|c\.us|lid)$")
_PHONE = re.compile(r"^\+?[\d\s().-]+$")


def normalize_number(value):
    """JID or phone string -> digits only ('1416...@s.whatsapp.net'
    and '+1 (416) ...' both become '1416...'). Anything else — junk
    wrapped around digits, unknown domains — returns "" so it can
    never match the paired number (Neon trust-core)."""
    text = str(value or "").strip()
    if "@" in text:
        match = _JID.match(text)
        return match.group(1) if match else ""
    if not _PHONE.match(text):
        return ""
    digits = re.sub(r"\D", "", text)
    return digits if 5 <= len(digits) <= 15 else ""


def mask_number(value):
    digits = normalize_number(value)
    if len(digits) < 5:
        return "•••"
    return f"+{digits[:1]} ••• ••• {digits[-4:]}"


class RateLimiter:
    """Human pace: minimum gap between replies + per-minute cap.
    Excess replies are dropped with a count, never queued into a
    burst — bursts are what get numbers flagged."""

    def __init__(self, min_gap=1.2, per_minute=12, clock=time.time):
        self.min_gap = min_gap
        self.per_minute = per_minute
        self.clock = clock
        self.sent_at = []
        self.dropped = 0

    def allow(self):
        now = self.clock()
        self.sent_at = [t for t in self.sent_at if now - t < 60]
        if self.sent_at and now - self.sent_at[-1] < self.min_gap:
            self.dropped += 1
            return False
        if len(self.sent_at) >= self.per_minute:
            self.dropped += 1
            return False
        self.sent_at.append(now)
        return True

    def delay_before_next(self):
        if not self.sent_at:
            return 0.0
        return max(0.0, self.min_gap - (self.clock() - self.sent_at[-1]))


class WhatsAppControl:
    """One bridge session's command handler.

    Injected context (all optional except identity/transport for
    signing paths): briefing() -> list[str], pending() -> list[dict],
    gallery() -> (text, image_path_or_None), set_voice(on) -> str,
    set_model(name) -> str, chat(text) -> str, plan(topic) -> str,
    vision(question) -> str, pause()/resume() -> str.
    """

    def __init__(self, identity=None, transport=None, policy=None,
                 paired_number="", allowlist=(), refuse_strangers=False,
                 clock=time.time, **context):
        self.identity = identity
        self.transport = transport
        self.policy = policy
        self.paired_number = normalize_number(paired_number)
        self.allowlist = {normalize_number(n) for n in allowlist if n}
        self.refuse_strangers = refuse_strangers
        self.clock = clock
        self.context = context
        # Ordered bounded dedup: evict OLDEST ids, never arbitrary
        # recent ones (a set slice replayed fresh commands).
        self.sent_ids = OrderedDict()
        self.seen_ids = OrderedDict()
        self.checkpoints = {}  # hash -> staged protected checkpoint
        self._proposal_limiter = RateLimiter(min_gap=0, per_minute=20,
                                             clock=clock)

    # -- authorization -------------------------------------------------
    def authorized(self, sender):
        digits = normalize_number(sender)
        if not digits:
            return False
        if self.paired_number and digits == self.paired_number:
            return True
        return digits in self.allowlist

    # -- entry point ---------------------------------------------------
    def handle(self, event):
        """Bridge message event -> reply dict {to, text, image?} or
        None for silence. Never raises on bad input."""
        if not isinstance(event, dict):
            return None
        msg_id = event.get("id") or ""
        if msg_id:
            if msg_id in self.seen_ids or msg_id in self.sent_ids:
                return None
            self._remember(self.seen_ids, msg_id)
        raw_text = event.get("text")
        text = raw_text.strip() if isinstance(raw_text, str) else ""
        if text.startswith(REPLY_MARKER):
            return None  # our own reply echoed in self-chat
        sender = event.get("from") or event.get("remoteJid") or ""
        if event.get("fromMe"):
            # Own messages count only in self-chat (remote == paired).
            if normalize_number(event.get("remoteJid")) != self.paired_number \
                    or not self.paired_number:
                return None
            sender = self.paired_number
        if not self.authorized(sender):
            if self.refuse_strangers:
                return self._reply(event, "Not registered. Mya takes "
                                   "commands from Jero only.")
            return None
        try:
            reply = self._dispatch(sender, text,
                                   bool(event.get("hasImage")))
        except Exception:  # plain failure, never a crash loop; the
            # raw exception (paths, internals) stays off WhatsApp
            reply = ("That failed on the laptop. Nothing was signed; "
                     "check the app log.")
        if reply is None:
            return None
        if isinstance(reply, dict):
            reply.setdefault("to", event.get("remoteJid") or sender)
            if reply.get("text"):
                reply["text"] = REPLY_MARKER + reply["text"]
            return reply
        return self._reply(event, reply)

    def _reply(self, event, text):
        return {"to": event.get("remoteJid") or event.get("from") or "",
                "text": REPLY_MARKER + text}

    @staticmethod
    def _remember(store, msg_id, cap=2000):
        store[msg_id] = True
        while len(store) > cap:
            store.popitem(last=False)

    def note_sent(self, msg_id):
        if msg_id:
            self._remember(self.sent_ids, msg_id)

    # -- dispatch ------------------------------------------------------
    def _dispatch(self, sender, text, has_image):
        intent = whatsapp.parse_intent(text, has_image=has_image)
        kind = intent["intent"]
        if kind == "vision":
            fn = self.context.get("vision")
            return fn(intent["question"]) if fn else (
                "Image received. Gemma vision is not wired on this "
                "machine yet — ask me in the app.")
        if kind == "render":
            return self._queue(sender, "render", intent["prompt"])
        if kind == "plan":
            fn = self.context.get("plan")
            return fn(intent["topic"]) if fn else (
                f"Plan noted: {intent['topic']}. Open the app and I'll "
                "draft it with the planner.")
        if kind == "chat":
            fn = self.context.get("chat")
            if fn:
                return fn(intent["text"])
            return ("I'm here. Try: status · pending · queue render "
                    "<prompt> · help")
        cmd = intent["cmd"]
        if cmd == "help":
            return whatsapp.HELP_TEXT
        if cmd in ("status", "briefing"):
            fn = self.context.get("briefing")
            lines = fn() if fn else ["Command center state unavailable."]
            return "\n".join(lines)
        if cmd == "pending":
            return self._pending()
        if cmd == "memory":
            return self._triage_memory(intent["query"])
        if cmd == "logs":
            return self._triage_logs()
        if cmd == "draft":
            return self._draft(sender, intent["text"])
        if cmd == "stage":
            return self._stage(sender, intent["hash"])
        if cmd == "queue":
            return self._queue(sender, intent["kind"], intent["task"])
        if cmd == "schedule":
            return self._queue(sender, "schedule",
                               f"{intent['when']} {intent['goal']}")
        if cmd in ("approve", "reject", "kill"):
            verdict = "approve" if cmd == "approve" else "reject"
            reply = self._decide(sender, intent["hash"], verdict,
                                 intent.get("reason", ""), confirm=False)
            if cmd == "kill":
                reply += " This requests rejection only. It does not stop running work."
            return reply
        if cmd == "confirm":
            return self._confirm(sender, intent["hash"])
        if cmd == "gallery":
            fn = self.context.get("gallery")
            if not fn:
                return "Gallery is in the app under Images."
            text_out, image = fn()
            return {"text": text_out, "image": image}
        if cmd == "model":
            fn = self.context.get("set_model")
            return fn(intent["model"]) if fn else (
                f"Model switch to {intent['model']} staged — it applies "
                "on the laptop console, not from a message alone.")
        if cmd == "voice":
            fn = self.context.get("set_voice")
            return fn(intent["on"]) if fn else (
                f"Voice {'on' if intent['on'] else 'off'} noted.")
        if cmd in ("music", "tracks", "ambience"):
            fn = self.context.get("music")
            if fn:
                try:
                    ack = fn(text)
                except (OSError, RuntimeError, ValueError):
                    ack = None
                if isinstance(ack, str) and ack.strip():
                    return ack
            # No desktop audio callback registered: say so plainly
            # instead of reporting playback from a detached in-memory
            # player (Astra #7).
            return ("Music control is not paired to desktop audio yet "
                    "— playback unconfirmed. Use the "
                    "app player.")
        if cmd in ("pause", "resume"):
            fn = self.context.get(cmd)
            return fn() if fn else f"{cmd} noted."
        return "Unknown command. Try help."

    # -- jobs ----------------------------------------------------------
    def _queue(self, sender, kind, task):
        if not self.identity or not self.transport:
            return ("Queueing needs the laptop node identity; it is "
                    "not loaded here. Nothing was signed.")
        if self.policy is None:
            return ("Queueing needs the laptop policy; it is not "
                    "loaded here. Nothing was signed.")
        if not isinstance(task, str) or not task.strip():
            return "Queue needs a task description. Nothing was signed."
        if len(task) > 4000 or any(
                ord(c) < 32 and c not in "\n\t" for c in task):
            return ("Task too long or contains control characters. "
                    "Nothing was signed.")
        if not self._proposal_limiter.allow():
            return ("Too many queued proposals this minute; wait and "
                    "retry. Nothing was signed.")
        job_type = whatsapp.QUEUE_KINDS.get(kind) or (
            "schedule" if kind == "schedule" else None)
        if job_type is None:
            return (f"Unknown queue kind {kind!r}. Try render, "
                    "kaggle, cloud, worker, research, schedule.")
        if job_type == "render_batch":
            payload = {"prompt": task, "project": "jero-terminal",
                       "jtpixel": True, "images": 4,
                       "queued_via": "whatsapp"}
            cost = {"images": 4, "gpu_hours": 0.4}
        elif job_type == "kaggle_launch":
            payload = {"topic": task, "kernel": "", "queued_via": "whatsapp"}
            cost = {"gpu_hours": 2.0}
        elif job_type == "cloud_inference":
            payload = {"provider": "openrouter", "model": "openrouter/free",
                       "task": task, "queued_via": "whatsapp"}
            cost = {"estimated_tokens": 20000, "free_tier": True}
        elif job_type == "qemu_worker":
            payload = {"task": task, "vcpus": 2, "ram_mb": 2048,
                       "time_budget_minutes": 60, "model": "heretic",
                       "queued_via": "whatsapp"}
            from .worker import validate_budget
            if validate_budget(payload):
                return "Worker model or limits unavailable. Nothing was signed."
            cost = {"minutes": 60, "vcpus": 2, "ram_mb": 2048}
        elif job_type == "schedule":
            when, _, goal = task.partition(" ")
            payload = {"when": when, "goal": goal, "queued_via": "whatsapp"}
            cost = {}
        else:  # research (kind validated above)
            payload = {"topic": task, "queued_via": "whatsapp"}
            cost = {"minutes": 30}
        envelope = envelope_mod.make_envelope(
            self.identity, job_type, payload, cost=cost)
        tier, reasons = policy_mod.classify(envelope, self.policy)
        self.transport.put_proposal(envelope)
        return (f"Queued {kind} as signed proposal "
                f"{envelope['envelope_hash'][:16]}… tier={tier} "
                f"({'; '.join(reasons)}). "
                + ("Needs local owner review on the laptop."
                   if policy_mod.is_protected(envelope, tier) else
                   "Auto tier — laptop may run it."
                   if tier == "auto" else
                   f"Waiting for {tier} approval: pending, then "
                   f"approve {envelope['envelope_hash'][:16]}"))

    # -- read-only triage (Grok build round 4) -------------------------
    # Status/memory/logs/draft/stage over WhatsApp. Read paths write
    # nothing; draft/stage create laptop-side proposals/checkpoints
    # only. WhatsApp never signs — protected work waits for the
    # desktop owner, exactly as approve already behaved.
    def _triage_memory(self, query):
        fn = self.context.get("memory_search")
        if not fn:
            return ("Memory search is not wired on this machine yet "
                    "— nothing was read or written.")
        results = fn(query) or []
        if not results:
            return f"No memory matches for {query!r}. (read-only)"
        lines = [f"Memory matches for {query!r} "
                 "(untrusted-tagged, read-only):"]
        for item in list(results)[:5]:
            text = item.get("text") if isinstance(item, dict) else item
            lines.append(f"- {str(text)[:160]}")
        lines.append("Promotion to curated memory needs Jero on "
                     "the desktop; nothing was written.")
        return "\n".join(lines)

    def _triage_logs(self):
        fn = self.context.get("logs")
        if not fn:
            return ("Logs are not wired on this machine yet — "
                    "nothing was read.")
        lines = [str(line)[:200] for line in (fn() or [])][-10:]
        return "\n".join(lines) if lines else "No recent log lines."

    def _draft(self, sender, text):
        if not self.identity or not self.transport:
            return ("Drafting needs the laptop node identity; it is "
                    "not loaded here. Nothing was signed.")
        envelope = envelope_mod.make_envelope(
            self.identity, "custom",
            {"draft": text, "queued_via": "whatsapp",
             "staged_only": True, "source": "whatsapp"})
        tier, reasons = policy_mod.classify(envelope, self.policy)
        self.transport.put_proposal(envelope)
        return (f"Draft staged as signed proposal "
                f"{envelope['envelope_hash'][:16]}… tier={tier} "
                f"({'; '.join(reasons)}) — sign on desktop to run "
                "it. Nothing was signed over WhatsApp.")

    def _stage(self, sender, prefix):
        if not self.identity or not self.transport:
            return ("Staging needs the laptop node identity; not "
                    "loaded here. Nothing was signed.")
        matches = self._find(prefix)
        if len(matches) != 1:
            return f"Hash prefix matches {len(matches)} proposals."
        envelope = matches[0]
        ok, problems = envelope_mod.verify_envelope(envelope)
        if not ok:
            return "Envelope invalid: " + "; ".join(problems)
        tier, _ = policy_mod.classify(envelope, self.policy)
        expires = int(self.clock()) + CONFIRM_WINDOW_SECONDS
        self.checkpoints[envelope["envelope_hash"]] = {
            "envelope_hash": envelope["envelope_hash"],
            "job_type": envelope["job_type"], "tier": tier,
            "staged_by": mask_number(sender),
            "expires_at": expires, "state": "waiting-desktop"}
        return (f"{envelope['job_type']} "
                f"{envelope['envelope_hash'][:16]}… tier={tier} "
                "checkpoint staged, not signed — sign on desktop "
                f"(staging expires in "
                f"{CONFIRM_WINDOW_SECONDS // 60} min). "
                "Nothing was signed over WhatsApp.")

    def _pending(self):
        if not self.transport:
            return "No job transport loaded here."
        # Only VERIFIED trusted decisions hide a proposal: an
        # untrusted/invalid decision must not bury pending work.
        proposals = {p.get("envelope_hash"): p
                     for p in self.transport.pending()
                     if isinstance(p, dict)}
        decided = set()
        for d in self.transport.decisions():
            env = proposals.get(d.get("envelope_hash")) \
                if isinstance(d, dict) else None
            if env is None:
                continue
            ok, _ = envelope_mod.verify_decision(
                d, env, now=int(self.clock()))
            if ok and (policy_mod.decision_satisfies(
                    d, policy_mod.classify(env, self.policy)[0],
                    self.policy)
                    or policy_mod.denial_satisfies(d, self.policy)):
                decided.add(d["envelope_hash"])
        pending = [p for h, p in proposals.items() if h not in decided]
        if not pending:
            return "No approvals waiting."
        lines = [f"{len(pending)} waiting:"]
        for env in pending[:10]:
            tier, _ = policy_mod.classify(env, self.policy)
            lines.append(f"{env['envelope_hash'][:16]} {env['job_type']} "
                         f"tier={tier} proposer={env.get('proposer', '?')}")
        lines.append("approve <hash> · reject <hash>")
        return "\n".join(lines)

    def _find(self, prefix):
        prefix = str(prefix or "").strip().lower()
        if len(prefix) < 8 or not re.fullmatch(r"[0-9a-f]+", prefix):
            return []
        return [p for p in self.transport.proposals()
                if isinstance(p, dict)
                and str(p.get("envelope_hash", "")).startswith(prefix)]

    def _decide(self, sender, prefix, verdict, reason, confirm):
        if not self.identity or not self.transport:
            return ("Signing needs the laptop approver identity; not "
                    "loaded here. Nothing was signed.")
        if len(str(prefix or "").strip()) < 8:
            return ("Hash prefix too short: use at least 8 hex "
                    "characters from pending.")
        matches = self._find(prefix)
        if len(matches) != 1:
            return f"Hash prefix matches {len(matches)} proposals."
        envelope = matches[0]
        ok, problems = envelope_mod.verify_envelope(
            envelope, now=int(self.clock()))
        if not ok:
            return "Envelope invalid: " + "; ".join(problems)
        prior = self._prior_state(envelope)
        if prior:
            return prior
        tier, _ = policy_mod.classify(envelope, self.policy)
        if verdict == "approve" and policy_mod.is_protected(envelope, tier):
            # Owner-only: WhatsApp stages a pause-and-resume
            # checkpoint, never signs (Astra #2, Gemini #8). The
            # exact envelope stays pending; desktop owner review
            # resumes it, checkpoint expiry voids the staging.
            self._prune_checkpoints()
            existing = self.checkpoints.get(envelope["envelope_hash"])
            if existing is None:
                if len(self.checkpoints) >= 100:
                    return ("Too many staged checkpoints; review on "
                            "the laptop first. Nothing was signed.")
                expires = int(self.clock()) + CONFIRM_WINDOW_SECONDS
                self.checkpoints[envelope["envelope_hash"]] = {
                    "envelope_hash": envelope["envelope_hash"],
                    "job_type": envelope["job_type"], "tier": tier,
                    "staged_by": mask_number(sender),
                    "expires_at": expires, "state": "waiting-desktop"}
            # Repeated approve never extends the staging expiry.
            return (f"Protected {envelope['job_type']} "
                    f"{envelope['envelope_hash'][:16]}… tier={tier} "
                    "checkpoint staged, not signed — stays pending "
                    "for explicit "
                    "local owner review on the laptop (staging "
                    f"expires in {CONFIRM_WINDOW_SECONDS // 60} min). "
                    "WhatsApp cannot approve it; nothing was signed.")
        return self._sign(envelope, verdict, reason, tier)

    def _prior_state(self, envelope):
        """Plain refusal when the proposal already has a terminal
        result or a verified trusted decision — no competing
        decisions over decided work."""
        ref = envelope["envelope_hash"]
        results = getattr(self.transport, "results", None)
        if results:
            for r in results():
                if isinstance(r, dict) \
                        and r.get("envelope_hash") == ref \
                        and r.get("status") in ("done", "failed",
                                                "rejected") \
                        and not (isinstance(r.get("detail"), dict)
                                 and r["detail"].get("dry_run")):
                    return (f"Already {r['status']}: "
                            f"{ref[:16]}… is finished; no new "
                            "decision signed.")
        decisions = getattr(self.transport, "decisions", None)
        if decisions:
            tier, _ = policy_mod.classify(envelope, self.policy)
            for d in decisions():
                if not isinstance(d, dict) \
                        or d.get("envelope_hash") != ref:
                    continue
                ok, _ = envelope_mod.verify_decision(
                    d, envelope, now=int(self.clock()))
                if ok and (policy_mod.denial_satisfies(d, self.policy)
                           or policy_mod.decision_satisfies(
                               d, tier, self.policy)):
                    return (f"Already decided ({d.get('verdict')} by "
                            f"{d.get('approver')}): {ref[:16]}…; no "
                            "competing decision signed.")
        return None

    def _prune_checkpoints(self):
        now = int(self.clock())
        for ref in [r for r, cp in self.checkpoints.items()
                    if now > cp.get("expires_at", 0)]:
            del self.checkpoints[ref]

    def resume_checkpoint(self, envelope_hash, *, owner_local=False,
                          now=None):
        """Desktop owner resumes a staged checkpoint. WhatsApp and
        remote callers can never resume; expired staging is void.
        Resuming does not sign — owner review still decides."""
        if not owner_local:
            return {"resumed": False,
                    "reason": "checkpoint resume is local-owner only"}
        cp = self.checkpoints.get(envelope_hash)
        if cp is None:
            return {"resumed": False, "reason": "no such checkpoint"}
        now = int(self.clock() if now is None else now)
        if now > cp["expires_at"]:
            del self.checkpoints[envelope_hash]
            return {"resumed": False, "reason": "checkpoint expired"}
        if self.transport is not None:
            matches = [p for p in self.transport.proposals()
                       if isinstance(p, dict)
                       and p.get("envelope_hash") == envelope_hash]
            if len(matches) != 1:
                return {"resumed": False,
                        "reason": "staged proposal no longer present"}
            ok, problems = envelope_mod.verify_envelope(
                matches[0], now=now)
            if not ok:
                return {"resumed": False,
                        "reason": "envelope invalid: "
                                  + "; ".join(problems)}
            prior = self._prior_state(matches[0])
            if prior:
                return {"resumed": False, "reason": prior}
        cp["state"] = "resumed-for-owner-review"
        return {"resumed": True, **cp}

    def _confirm(self, sender, prefix):
        # Confirm no longer signs anything (0.9.2): protected work
        # needs local owner review; unprotected work uses approve.
        return ("Confirm does not sign over WhatsApp. Protected "
                "(Jero-tier) work needs explicit local owner review "
                "on the laptop; other work: approve <hash>.")

    def _sign(self, envelope, verdict, reason, tier):
        if self.policy is None:
            return ("Not signed: laptop policy is not loaded here; "
                    "fail closed rather than classify against "
                    "defaults.")
        # Stamp the role this identity is ACTUALLY trusted for,
        # never the tier's role by assumption.
        role = None
        for candidate in ("jero", "mya"):
            if self.identity.node_id in policy_mod.trusted_approvers(
                    self.policy, candidate):
                role = candidate
                break
        if role is None:
            return (f"Not signed: this laptop identity "
                    f"({self.identity.node_id}) is not registered in "
                    "trusted_approvers. Register it on the laptop "
                    "(node.cli approver) — fail closed until then.")
        decision = envelope_mod.make_decision(
            self.identity, envelope, verdict, role, reason=reason,
            now=int(self.clock()))
        satisfied = (policy_mod.denial_satisfies(decision, self.policy)
                     if verdict == "reject" else
                     policy_mod.decision_satisfies(decision, tier,
                                                   self.policy))
        if not satisfied:
            return (f"Not signed: this laptop identity "
                    f"({self.identity.node_id}) is trusted as {role}, "
                    f"which does not cover {tier} tier. Fail closed.")
        self.transport.put_decision(decision)
        action = "approved" if verdict == "approve" else "rejected"
        return (f"{action} {envelope['job_type']} "
                f"{envelope['envelope_hash'][:16]}… as {role}, signed "
                f"decision {decision['decision_hash'][:16]}…")
