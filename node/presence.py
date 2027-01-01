"""Mya presence state machine (0.7 alive pass).

Presentation only: the state shown is real (voice queue speaking,
jobs running, approvals pending). Animation (breathing, parallax,
speaking glow) never invents data. No fake lip-sync: speaking is
a VOX/glow indicator synced to the voice queue.
"""

STATES = ("idle", "speaking", "thinking", "alert", "stale", "music", "muted",
          "checking", "listening", "parked", "error", "empty", "empty_queue", "offline")


def presence_state(state, reduced_motion=False):
    """Real state -> presence. Priority: alert (approvals waiting)
    > speaking (voice queue) > thinking (jobs running) > idle."""
    # Stale heartbeat: no fake alive idle (improvement 2).
    age, interval = state.get("heartbeat_age_s"), state.get("heartbeat_interval_s") or 1800
    if age is not None and age > 2 * interval and not (state.get("pending") or state.get("voice_speaking")):
        return {"state": "stale", "label": "stale — heartbeat old",
                "animate": False, "reduced_motion": bool(reduced_motion),
                "head_asset": "assets/mya-head.png",
                "head_profile_asset": "assets/mya-head-profile.png"}
    pending = state.get("pending") or 0
    running = state.get("running") or 0
    speaking = bool(state.get("voice_speaking"))
    if pending:
        name, label = "alert", f"{pending} approval{'' if pending == 1 else 's'} waiting"
    elif speaking:
        name, label = "speaking", "speaking"  # music never overrides voice
    elif state.get("music_playing"):
        name, label = "music", "music playing"
    elif running:
        name, label = "thinking", f"{running} job{'' if running == 1 else 's'} running"
    else:
        name, label = "idle", "here, listening"
    return {
        "alive": name != "stale",
        "gaze": ("approvals" if pending else "voice" if speaking
                 else "jobs" if running else "you"),
        "memory_label": state.get("memory_label") or "memory: keyword recall",
        "render_label": state.get("render_label") or "render gallery: unknown",
        "state": name,
        "label": label,
        "animate": not reduced_motion,
        "reduced_motion": bool(reduced_motion),
        "head_asset": "assets/mya-head.png",
        "head_profile_asset": "assets/mya-head-profile.png",
    }

def briefing_summary(items):
    """At most 3 material lines, or plain 'quiet'."""
    lines = [str(i) for i in (items or []) if str(i).strip()][:3]
    return lines or ["quiet"]
