"""Proactivity looks (Grok round 8): local-time label, material-only
events, option chips with why. Chips navigate/propose, never execute."""
import time

def time_look(now=None):
    hour = time.localtime(now).tm_hour if now else time.localtime().tm_hour
    if 5 <= hour < 12: return "morning"
    if 12 <= hour < 17: return "afternoon"
    if 17 <= hour < 22: return "evening"
    return "night"

def material_events(state):
    state = state or {}; items = []
    if state.get("pending"): items.append(f"{state['pending']} waiting for you")
    if state.get("failed"): items.append(f"{state['failed']} failed")
    if state.get("promotions_pending"):
        items.append(f"{state['promotions_pending']} memory suggestion(s) to review")
    if state.get("disk_low"): items.append("disk low")
    if state.get("heartbeat_stale"): items.append("heartbeat stale")
    if state.get("ledger_ok") is False: items.append("ledger check failed")
    return items[:3]

def option_chips(state, look):
    state = state or {}; chips = []
    if state.get("pending"):
        chips.append({"id": "review-pending", "label": f"Review {state['pending']}",
                      "why": "Approvals are waiting. Nothing runs until you sign.",
                      "action": "nav", "target": "tasks"})
    if state.get("promotions_pending"):
        chips.append({"id": "review-memory", "label": "Review memory suggestions",
                      "why": "Suggestions never promote themselves; you decide.",
                      "action": "nav", "target": "reference"})
    if look == "morning" and not state.get("briefed"):
        chips.append({"id": "morning-brief", "label": "Morning look",
                      "why": "Pending, queue and heartbeat from real state only.",
                      "action": "nav", "target": "home"})
    if not chips:
        chips.append({"id": "quiet", "label": "All quiet",
                      "why": "No material changes. Nothing to do.",
                      "action": "nav", "target": "home"})
    return chips[:3]
