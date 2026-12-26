"""WhatsApp control channel — interface + parser, no live credentials.

Trust model (the important part): a WhatsApp message alone NEVER
executes anything and never signs anything. Jero's registered sender
number may *stage* an intent (status, pending, approve/reject a hash,
pause/resume). Staged approve/reject intents become real only when the
laptop turns them into a signed decision with Jero's approver identity
— which requires the pairing step on the laptop, done by Jero, and a
confirmation echo back on WhatsApp naming the envelope hash and tier.
Unknown senders are refused outright. Publish/spend/destructive can
never be approved over WhatsApp at all; those stay in-person.

Pairing options (Jero picks, none chosen silently — see README):
  A. WhatsApp Business / Cloud API: official, needs Meta app + number.
  B. Linked-device bridge on the laptop: uses his own number, unofficial.
This module is the parser + authorization gate both options share.
"""

import re

COMMANDS = ("help", "status", "pending", "approve", "reject",
            "pause", "resume")
_HASH = re.compile(r"^[0-9a-f]{12,64}$")
NEVER_WHATSAPP = ("publish", "spend", "destructive")


def parse_command(text):
    """Parse a WhatsApp message into {cmd, args} or raise ValueError."""
    parts = (text or "").strip().lower().split()
    if not parts:
        raise ValueError("empty command")
    cmd = parts[0].lstrip("/")
    if cmd not in COMMANDS:
        raise ValueError(f"unknown command {cmd!r}; try help")
    if cmd in ("approve", "reject"):
        if len(parts) < 2 or not _HASH.match(parts[1]):
            raise ValueError(f"{cmd} needs an envelope hash prefix")
        return {"cmd": cmd, "hash": parts[1],
                "reason": " ".join(parts[2:])}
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
    if parsed["cmd"] in ("approve", "reject") and job_type in NEVER_WHATSAPP:
        raise PermissionError(
            f"{job_type} can never be approved over WhatsApp")
    parsed["staged_by"] = "whatsapp"
    parsed["needs_signed_decision"] = parsed["cmd"] in ("approve", "reject")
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
