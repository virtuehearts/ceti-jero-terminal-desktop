"""WhatsApp control channel — interface + parser, no live credentials.

Trust model (the important part): a WhatsApp message alone NEVER
executes anything and never signs anything. Jero's registered sender
number may *stage* an intent (status, pending, approve/reject a hash,
pause/resume). Staged approve/reject intents become real only when the
laptop turns them into a signed decision with Jero's approver identity
— which requires the pairing step on the laptop, done by Jero, and a
confirmation echo back on WhatsApp naming the envelope hash and tier.
Unknown senders are refused outright. Publish/spend/destructive need an
explicit confirmation step naming hash and tier; a single message
never signs them.

Route picked by Jero 2026-12-26: linked-device bridge on the laptop
(QR scan, his number) — bridge/whatsapp/bridge.mjs (Baileys) +
node/wa_bridge.py supervisor + node/wa_control.py handler. This
module stays the shared parser + authorization gate.
"""

import re

COMMANDS = ("help", "status", "briefing", "pending", "approve",
            "reject", "confirm", "pause", "resume", "kill", "queue",
            "schedule", "gallery", "model", "voice", "music", "tracks",
            "ambience", "memory", "logs", "draft", "stage")
QUEUE_KINDS = {"render": "render_batch", "kaggle": "kaggle_launch",
               "cloud": "cloud_inference", "worker": "qemu_worker",
               "research": "research"}
MODELS = ("heretic-9b", "heretic", "gemma-vision", "moss", "embeddinggemma")

HELP_TEXT = """Mya here. WhatsApp control:
status / briefing — command center summary
pending — approvals waiting
approve <hash> [reason] / reject <hash> [reason]
confirm — never signs; protected work needs local owner review
queue render <prompt> · queue kaggle <goal> · queue cloud <task>
queue worker <task> · queue research <topic>
schedule <when> <goal>
memory <query> — read-only memory search (untrusted-tagged)
logs — recent loop/heartbeat lines, read-only
draft <text> — stage a draft proposal; sign on desktop
stage <hash> — stage a checkpoint; sign on desktop
gallery — latest renders with JSON prompts
model heretic-9b|heretic|gemma-vision|moss|embeddinggemma
voice on|off
music play|pause|next|prev · music play <n|title> · tracks
pause / resume / kill <hash> (rejection only, does not stop running work)
make an image of X · plan X · or just talk to me.
Nothing executes from a message alone: jobs are signed proposals,
approvals are signed decisions, tiers apply."""
_HASH = re.compile(r"^[0-9a-f]{12,64}$")
NEVER_WHATSAPP = ("publish", "spend", "destructive")


def parse_command(text):
    """Parse a WhatsApp message into {cmd, args} or raise ValueError."""
    raw = (text or "").strip()
    parts = raw.split()
    if not parts:
        raise ValueError("empty command")
    cmd = parts[0].lower().lstrip("/")
    if cmd not in COMMANDS:
        raise ValueError(f"unknown command {cmd!r}; try help")
    rest = raw[len(parts[0]):].strip()
    if cmd in ("approve", "reject", "confirm", "kill", "stage"):
        if len(parts) < 2 or not _HASH.match(parts[1].lower()):
            raise ValueError(f"{cmd} needs an envelope hash prefix")
        return {"cmd": cmd, "hash": parts[1].lower(),
                "reason": " ".join(parts[2:])}
    if cmd == "queue":
        if len(parts) < 3 or parts[1].lower() not in QUEUE_KINDS:
            raise ValueError(
                "queue needs a kind and a task: queue "
                + "|".join(QUEUE_KINDS) + " <task>")
        kind = parts[1].lower()
        return {"cmd": "queue", "kind": kind,
                "job_type": QUEUE_KINDS[kind],
                "task": " ".join(parts[2:])}
    if cmd == "schedule":
        if len(parts) < 3:
            raise ValueError("schedule needs <when> <goal>")
        return {"cmd": "schedule", "when": parts[1],
                "goal": " ".join(parts[2:])}
    if cmd == "model":
        if len(parts) < 2 or parts[1].lower() not in MODELS:
            raise ValueError("model needs one of " + "|".join(MODELS))
        return {"cmd": "model", "model": parts[1].lower()}
    if cmd == "voice":
        if len(parts) < 2 or parts[1].lower() not in ("on", "off"):
            raise ValueError("voice needs on or off")
        return {"cmd": "voice", "on": parts[1].lower() == "on"}
    if cmd == "memory":
        if not rest:
            raise ValueError("memory needs a query")
        return {"cmd": "memory", "query": rest}
    if cmd == "draft":
        if not rest:
            raise ValueError("draft needs text")
        return {"cmd": "draft", "text": rest}
    if cmd == "logs":
        return {"cmd": "logs", "arg": rest}
    if cmd == "gallery":
        return {"cmd": "gallery", "arg": rest}
    return {"cmd": cmd}


def authorize(sender, registered_sender):
    """Only Jero's registered number may stage intents."""
    if not registered_sender:
        return False, "WhatsApp not paired yet"
    if sender != registered_sender:
        return False, "sender not registered"
    return True, "ok"


def stage_intent(sender, text, registered_sender, job_type=None):
    """Return a staged intent dict, or raise PermissionError/ValueError.

    The intent is data for the laptop to confirm and sign — it is not
    a decision and executes nothing by itself."""
    ok, why = authorize(sender, registered_sender)
    if not ok:
        raise PermissionError(why)
    parsed = parse_command(text)
    parsed["staged_by"] = "whatsapp"
    parsed["needs_signed_decision"] = parsed["cmd"] in (
        "approve", "reject", "kill", "confirm")
    parsed["needs_signed_proposal"] = parsed["cmd"] in (
        "queue", "schedule", "draft")
    # Publish/spend/destructive: local owner review only (0.9.2).
    # WhatsApp confirmation never signs them.
    parsed["needs_confirmation"] = (
        parsed["cmd"] in ("approve", "confirm")
        and job_type in NEVER_WHATSAPP)
    parsed["confirmation"] = (
        f"Staged: {parsed['cmd']}"
        + (f" {parsed['hash']}" if "hash" in parsed else "")
        + ". Reply confirm on the laptop console to sign, or ignore.")
    return parsed


_IMAGE_RE = re.compile(
    r"^(?:make|draw|render|generate)(?: me)? an? image(?: of)?\s+(.+)$",
    re.IGNORECASE)
_PLAN_RE = re.compile(r"^plan(?: the)? (.+)$", re.IGNORECASE)


def parse_intent(text, has_image=False):
    """Free-text WhatsApp message -> intent. Authorization is separate
    (stage_intent); this only classifies.

    - "make an image of X" -> render proposal (approval tiers apply)
    - image attached -> vision question for Gemma multimodal
    - "plan ..." -> planner goal (game planning included)
    - known commands -> command intent
    - anything else -> chat with Mya (local model or approved cloud)
    """
    text = (text or "").strip()
    if has_image:
        return {"intent": "vision", "question": text or "What is in this image?",
                "model": "gemma-vision"}
    m = _IMAGE_RE.match(text)
    if m:
        return {"intent": "render", "prompt": m.group(1).strip(),
                "job_type": "render_batch",
                "note": "signed proposal; approval tiers apply; "
                        "reply carries image + JSON sidecar summary"}
    m = _PLAN_RE.match(text)
    if m:
        return {"intent": "plan", "topic": m.group(1).strip()}
    try:
        parsed = parse_command(text)
        return {"intent": "command", **parsed}
    except ValueError:
        return {"intent": "chat", "text": text,
                "route": "local Heretic/Gemma or approved cloud route"}
