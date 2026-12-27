"""WhatsApp message handling for the linked-device bridge (0.5.1).

Trust model, unchanged from node/whatsapp.py and enforced here:
- Only Jero's paired number (self-chat) or an explicitly allowlisted
  number may command Mya. Strangers get silence by default.
- A message alone never signs. Queue/schedule become signed proposals
  from the laptop node identity; approve/reject become signed
  decisions ONLY if that identity is registered in policy
  trusted_approvers for the role (fail closed, plain reply otherwise).
- publish/spend/destructive need a second explicit step: approve
  stages and echoes hash + tier, confirm <hash> from the same sender
  within the window signs. One message never signs them.
- Mya's own replies carry a marker and their ids are tracked, so the
  self-chat never loops.
"""

import re
import time

from . import envelope as envelope_mod
from . import policy as policy_mod
from . import whatsapp

REPLY_MARKER = "Mya // "
CONFIRM_WINDOW_SECONDS = 600
_DIGITS = re.compile(r"\D+")


def normalize_number(value):
    """JID or phone string -> digits only ('1416...@s.whatsapp.net'
    and '+1 (416) ...' both become '1416...')."""
    return _DIGITS.sub("", str(value or "").split("@")[0].split(":")[0])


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
        self.sent_ids = set()
        self.seen_ids = set()
        self.pending_confirms = {}  # hash -> {sender, verdict, expires}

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
        msg_id = event.get("id") or ""
        if msg_id:
            if msg_id in self.seen_ids or msg_id in self.sent_ids:
                return None
            self.seen_ids.add(msg_id)
            if len(self.seen_ids) > 2000:
                self.seen_ids = set(list(self.seen_ids)[-1000:])
        text = (event.get("text") or "").strip()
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
        except Exception as exc:  # plain failure, never a crash loop
            reply = f"That failed: {exc}"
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

    def note_sent(self, msg_id):
        if msg_id:
            self.sent_ids.add(msg_id)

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
        if cmd == "queue":
            return self._queue(sender, intent["kind"], intent["task"])
        if cmd == "schedule":
            return self._queue(sender, "schedule",
                               f"{intent['when']} {intent['goal']}")
        if cmd in ("approve", "reject", "kill"):
            verdict = "approve" if cmd == "approve" else "reject"
            return self._decide(sender, intent["hash"], verdict,
                                intent.get("reason", ""), confirm=False)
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
                return fn(text)
            from . import music as music_mod
            if not hasattr(self, "_player"):
                self._player = music_mod.PlayerState()
            return music_mod.music_command(self._player, text) or \
                "Try: music play · music next · tracks"
        if cmd in ("pause", "resume"):
            fn = self.context.get(cmd)
            return fn() if fn else f"{cmd} noted."
        return "Unknown command. Try help."

    # -- jobs ----------------------------------------------------------
    def _queue(self, sender, kind, task):
        if not self.identity or not self.transport:
            return ("Queueing needs the laptop node identity; it is "
                    "not loaded here. Nothing was signed.")
        job_type = whatsapp.QUEUE_KINDS.get(kind) or (
            "schedule" if kind == "schedule" else None)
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
                       "minutes": 60, "model": "local",
                       "queued_via": "whatsapp"}
            cost = {"minutes": 60, "vcpus": 2, "ram_mb": 2048}
        elif job_type == "schedule":
            when, _, goal = task.partition(" ")
            payload = {"when": when, "goal": goal, "queued_via": "whatsapp"}
            cost = {}
        else:  # research
            payload = {"topic": task, "queued_via": "whatsapp"}
            cost = {"minutes": 30}
        envelope = envelope_mod.make_envelope(
            self.identity, job_type, payload, cost=cost)
        tier, reasons = policy_mod.classify(envelope, self.policy)
        self.transport.put_proposal(envelope)
        return (f"Queued {kind} as signed proposal "
                f"{envelope['envelope_hash'][:16]}… tier={tier} "
                f"({'; '.join(reasons)}). "
                + ("Auto tier — laptop may run it."
                   if tier == "auto" else
                   f"Waiting for {tier} approval: pending, then "
                   f"approve {envelope['envelope_hash'][:16]}"))

    def _pending(self):
        if not self.transport:
            return "No job transport loaded here."
        decided = {d.get("envelope_hash")
                   for d in self.transport.decisions()}
        pending = [p for p in self.transport.pending()
                   if p.get("envelope_hash") not in decided]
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
        matches = [p for p in self.transport.proposals()
                   if p["envelope_hash"].startswith(prefix)]
        return matches

    def _decide(self, sender, prefix, verdict, reason, confirm):
        if not self.identity or not self.transport:
            return ("Signing needs the laptop approver identity; not "
                    "loaded here. Nothing was signed.")
        matches = self._find(prefix)
        if len(matches) != 1:
            return f"Hash prefix matches {len(matches)} proposals."
        envelope = matches[0]
        ok, problems = envelope_mod.verify_envelope(envelope)
        if not ok:
            return "Envelope invalid: " + "; ".join(problems)
        tier, _ = policy_mod.classify(envelope, self.policy)
        if envelope["job_type"] in whatsapp.NEVER_WHATSAPP and not confirm:
            self.pending_confirms[envelope["envelope_hash"]] = {
                "sender": normalize_number(sender), "verdict": verdict,
                "reason": reason,
                "expires": self.clock() + CONFIRM_WINDOW_SECONDS}
            return (f"Staged {verdict} for {envelope['job_type']} "
                    f"{envelope['envelope_hash'][:16]}… tier={tier}. "
                    "This class never signs from one message. Reply "
                    f"confirm {envelope['envelope_hash'][:16]} within "
                    "10 minutes to sign, or ignore.")
        return self._sign(envelope, verdict, reason, tier)

    def _confirm(self, sender, prefix):
        now = self.clock()
        self.pending_confirms = {
            h: c for h, c in self.pending_confirms.items()
            if c["expires"] > now}
        matches = [h for h in self.pending_confirms
                   if h.startswith(prefix)]
        if len(matches) != 1:
            return ("Nothing staged for that hash (or it expired). "
                    "approve <hash> first.")
        staged = self.pending_confirms.pop(matches[0])
        if staged["sender"] != normalize_number(sender):
            return "Confirmation must come from the sender who staged it."
        return self._decide(sender, prefix, staged["verdict"],
                            staged["reason"], confirm=True)

    def _sign(self, envelope, verdict, reason, tier):
        role = "jero" if tier == "jero" else "mya"
        decision = envelope_mod.make_decision(
            self.identity, envelope, verdict, role, reason=reason)
        if not policy_mod.decision_satisfies(decision, tier, self.policy):
            return (f"Not signed: this laptop identity "
                    f"({self.identity.node_id}) is not registered in "
                    f"trusted_approvers.{role}. Register it on the "
                    "laptop (node.cli approver) — fail closed until "
                    "then.")
        self.transport.put_decision(decision)
        return (f"{verdict}d {envelope['job_type']} "
                f"{envelope['envelope_hash'][:16]}… as {role}, signed "
                f"decision {decision['decision_hash'][:16]}…")
