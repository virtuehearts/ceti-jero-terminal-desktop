"""Mya presence state machine (0.7 alive pass).

Presentation only: the state shown is real (voice queue speaking,
jobs running, approvals pending). Animation (breathing, parallax,
speaking glow) never invents data. No fake lip-sync: speaking is
a VOX/glow indicator synced to the voice queue.
"""

STATES = ("idle", "speaking", "thinking", "alert")


def presence_state(state, reduced_motion=False):
    """Real state -> presence. Priority: alert (approvals waiting)
    > speaking (voice queue) > thinking (jobs running) > idle."""
    pending = state.get("pending") or 0
    running = state.get("running") or 0
    speaking = bool(state.get("voice_speaking"))
    if pending:
        name, label = "alert", f"{pending} approval{'' if pending == 1 else 's'} waiting"
    elif speaking:
        name, label = "speaking", "speaking"
    elif running:
        name, label = "thinking", f"{running} job{'' if running == 1 else 's'} running"
    else:
        name, label = "idle", "here, listening"
    return {
        "state": name,
        "label": label,
        "animate": not reduced_motion,
        "reduced_motion": bool(reduced_motion),
        "head_asset": "assets/mya-head.png",
        "head_profile_asset": "assets/mya-head-profile.png",
    }
