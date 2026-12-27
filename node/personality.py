"""Personality helpers (round 8).

Plain-spoken co-sysop. Suggestions always include why.
Never claims activity that did not happen.
"""


def suggest(text, why, source="desktop"):
    """A suggestion is text + why. It is not an action."""
    text = str(text or "").strip()
    why = str(why or "").strip()
    if not text or not why:
        raise ValueError("suggestion needs text and why")
    return {
        "text": text[:300],
        "why": why[:200],
        "source": source,
        "note": "Suggestion only. Tiers still decide. Nothing runs.",
    }


def no_fake_activity(state, claimed):
    """Refuse a claimed state that the real state does not support."""
    real = state.get("state") or "idle"
    if claimed == "speaking" and not state.get("voice_speaking"):
        return False, "not speaking — voice queue empty"
    if claimed == "thinking" and not state.get("running"):
        return False, "not thinking — no job running"
    if claimed == real or claimed in ("idle", "quiet", "stale", "muted"):
        return True, "matches real state"
    return False, f"claimed {claimed} but real state is {real}"
