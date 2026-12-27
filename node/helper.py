"""Mya active helper (0.11.21) — StoryBlocks-style options in the UI.

Like the plantlab helper and Jero Terminal's 2-3 story options, Mya
sits in the presence rail on every screen and offers 2-3 contextual
next actions derived from real state only. A chip either navigates
or composes a signed quick-create proposal through the normal tier
policy — it never executes protected work, never approves, and
always says plainly why she suggests it. Dismiss/snooze is local UI
state; the engine itself is pure and deterministic.
"""

SCREENS = ("home", "chat", "tasks", "studio", "sandbox", "world",
           "canvas", "reference", "lab", "voice", "settings")



def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def _n(state, key):
    value = state.get(key)
    return value if isinstance(value, int) and not isinstance(
        value, bool) else None


def _chip(cid, label, why, target, action="nav", propose=None):
    chip = {"id": cid, "label": label, "why": why, "target": target,
            "action": action,
            "note": ("Signed proposal — tiers still decide; nothing "
                     "protected runs without your tap."
                     if action == "propose" else
                     "Opens the screen. Nothing runs.")}
    if propose:
        chip["propose"] = propose
    return chip


def _pool(state):
    """(priority, screens, chip) from real state; lower = sooner."""
    out = []
    pending, queued, running = (_n(state, "pending"), _n(state, "queued"),
                                _n(state, "running"))
    links = state.get("links") or {}
    if pending:
        out.append((0, SCREENS, _chip(
            "approvals", f"Review {pending} pending approval" + ("s" if pending != 1 else ""),
            "Work is waiting on a decision only you can make.",
            "tasks")))
    if state.get("ledger_ok") is False:
        out.append((1, SCREENS, _chip(
            "ledger", "Look at the ledger failure",
            "The chain check failed — trust nothing downstream yet.",
            "tasks")))
    if state.get("identity_status") in ("missing", "invalid"):
        out.append((2, SCREENS, _chip(
            "identity", "Fix node identity",
            "Nothing can be signed until identity.dat is right.",
            "settings")))
    if _n(state, "promotions_pending"):
        out.append((3, SCREENS, _chip(
            "memory-review", "Review memory suggestions",
            f"{_plural(_n(state, 'promotions_pending'), 'suggestion')} waiting — "
            "nothing promotes itself.", "reference")))
    if state.get("heartbeat_stale"):
        out.append((3, SCREENS, _chip(
            "heartbeat", "Check the worker",
            "Heartbeat is stale — the loop may be asleep or stuck.",
            "tasks")))
    if running:
        out.append((4, ("home", "tasks", "canvas"), _chip(
            "running", f"Watch {_plural(running, 'running job')}",
            "Something is on the GPU/CPU right now.", "tasks")))
    if queued:
        out.append((5, ("home", "tasks"), _chip(
            "queued", f"See {_plural(queued, 'queued job')}",
            "They run in order; preempt is yours to call.", "tasks")))
    if state.get("next_schedule"):
        out.append((6, ("home", "tasks"), _chip(
            "schedule", "Next scheduled run",
            f"Coming up: {state['next_schedule']}.", "tasks")))
    gallery = _n(state, "gallery_images") or 0
    sidecars = _n(state, "gallery_sidecars") or 0
    if gallery and sidecars < gallery:
        out.append((7, ("home", "canvas", "studio"), _chip(
            "sidecars", "Gallery images missing prompts",
            f"{_plural(gallery - sidecars, 'image')} "
            f"{'has' if gallery - sidecars == 1 else 'have'} no JSON sidecar.",
            "canvas")))
    if links.get("whatsapp", "not paired") == "not paired":
        out.append((8, ("home", "settings"), _chip(
            "whatsapp", "Pair WhatsApp",
            "Then you can message me from your phone. It still "
            "cannot approve protected work.", "settings")))
    if state.get("voice_muted"):
        out.append((9, ("home", "voice"), _chip(
            "voice", "Voice is muted",
            "I am recording lines instead of speaking them.",
            "voice")))
    # Quiet-state creation options (StoryBlocks choices). Proposals
    # only; the tier policy decides what runs.
    if not pending and not running:
        out.append((10, ("home", "canvas", "world"), _chip(
            "render", "Propose a render batch",
            "Queue is clear and the GPU is free.",
            "canvas", "propose",
            {"kind": "render_batch",
             "text": "Jero Terminal scene, jtpixel style"})))
        out.append((11, ("home", "world", "chat"), _chip(
            "chapter", "Propose the next chapter",
            "Canon story work, local only, never auto-published.",
            "world", "propose",
            {"kind": "story_chapter",
             "text": "Next Jero Terminal chapter outline"})))
        out.append((12, ("home", "lab", "chat"), _chip(
            "research", "Propose a research brief",
            "15 minutes, sourced, provider named in the job.",
            "lab", "propose",
            {"kind": "research", "text": "Topic of your choice"})))
    out.append((13, ("reference", "chat", "home"), _chip(
        "skills", "Browse my skills",
        "Playbooks I can propose from — imports stay disabled "
        "until you approve.", "reference")))
    out.append((14, ("sandbox", "tasks"), _chip(
        "workers", "Check QEMU workers",
        "Isolated guests, no NIC by default.", "sandbox")))
    out.append((15, ("studio", "canvas"), _chip(
        "gallery", "Open the gallery",
        f"{_plural(gallery, 'image')} on disk with sidecars where recorded.",
        "canvas")))
    out.append((16, ("settings", "home"), _chip(
        "connections", "Connections and pairing",
        "WhatsApp, Drive, GitHub and the router live here.",
        "settings")))
    out.append((17, ("voice", "home"), _chip(
        "voicectl", "Voice controls",
        "Mute, interrupt and clip playback — voice stays on.",
        "voice")))
    out.append((18, ("chat", "home"), _chip(
        "talk", "Talk to me",
        "Anything else goes to chat; tools stay tiered.", "chat")))
    return out


def suggestions_for(state, screen="home", dismissed=(), limit=3):
    """2-3 chips for a screen: urgent global first, then contextual."""
    gone = set(dismissed or ())
    pool = sorted(_pool(state or {}), key=lambda item: item[0])
    picked, seen = [], set()
    for _prio, screens, chip in pool:
        if screen not in screens or chip["id"] in gone \
                or chip["id"] in seen:
            continue
        picked.append(chip)
        seen.add(chip["id"])
        if len(picked) >= max(2, min(3, limit)):
            break
    if len(picked) < 2:  # never leave her speechless
        for _prio, _screens, chip in pool:
            if chip["id"] in gone or chip["id"] in seen:
                continue
            picked.append(chip)
            seen.add(chip["id"])
            if len(picked) >= 2:
                break
    return picked[:3]


def all_screens(state):
    from .personality import suggest
    screens = {screen: suggestions_for(state, screen)
               for screen in SCREENS}
    for chips in screens.values():  # personality guard: why required
        for chip in chips:
            suggest(chip["label"], chip["why"])
    return screens
