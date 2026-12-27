"""Memory recall for briefing/helper (Grok round 8, adapted).

Real MemorySearch hits carry path/snippet; PromotionQueue records
carry state. Untrusted sources suggest only — never auto-promote.
"""

def recall_for_briefing(search, query="", limit=3):
    if not search or not str(query or "").strip():
        return []
    try:
        hits = search.search(query, limit=max(1, min(int(limit), 3)))
    except Exception:
        return []
    out = []
    for h in hits[:3]:
        path = str(h.get("path") or "unknown")
        out.append({"text": str(h.get("snippet") or "")[:180],
                    "source": path,
                    "trusted": path == "MEMORY.md" or path.startswith("memory/")})
    return out

def promotion_status(queue):
    if queue is None:
        return {"pending": 0, "label": "no promotion queue"}
    try:
        pending = sum(1 for r in queue.list() if r.get("state") == "review")
    except Exception:
        pending = 0
    return {"pending": pending,
            "label": (f"{pending} memory suggestion(s) waiting for your review"
                      if pending else "promotion queue empty")}

def may_promote(source):
    return str(source or "").lower() in ("owner", "system", "desktop")
