"""Voice presence (Grok round 8): ducking, alive-idle, urgent keep.
Never fakes speaking; stale heartbeat means no breathing."""

def should_duck_music(state):
    state = state or {}
    return bool(state.get("voice_speaking") or state.get("urgent_queued"))

def alive_idle(state):
    state = state or {}
    age, interval = state.get("heartbeat_age_s"), state.get("heartbeat_interval_s") or 1800
    if state.get("heartbeat_stale") or (age is not None and age > 2 * interval):
        return {"state": "stale", "animate": False, "label": "stale"}
    if state.get("voice_speaking"):
        return {"state": "speaking", "animate": True, "label": "speaking"}
    if state.get("voice_muted") or state.get("muted"):
        return {"state": "muted", "animate": False, "label": "muted"}
    return {"state": "idle", "animate": True, "label": "idle"}

def interrupt_keeps_urgent(lines, keep_urgent=True):
    if not keep_urgent: return []
    return [ln for ln in lines if ln.get("kind") in ("approval", "system", "urgent")]
