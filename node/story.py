"""Story editing with rating toggle (0.6).

Canon branch stays clean. R-rated branch is edited with local
uncensored models only (Heretic / MOSS uncensored): never cloud,
never auto-published, enforced here outside the model. Characters
are adults in canon and stay adults — minor terms in an adult-mode
prompt are refused outright.
"""
import re
from pathlib import Path

RATINGS = ("canon", "r_rated")
LOCAL_MODELS = ("heretic", "moss-uncensored")
_MINOR = re.compile(r"\b(minor|underage|child|children|kid|teen|"
                    r"schoolgirl|schoolboy|1[0-7]\s*(yo|years old))\b", re.I)

def branch_dir(root, rating):
    if rating not in RATINGS: raise ValueError(f"unknown rating {rating}")
    return Path(root) / ("story" if rating == "canon" else "story-r-rated")

def check_route(rating, provider, model, prompt=""):
    if rating == "r_rated":
        if provider != "local" or model not in LOCAL_MODELS:
            raise ValueError(
                "R-rated story work is local uncensored only — "
                f"refusing {provider}/{model}, never cloud")
        if _MINOR.search(prompt or ""):
            raise ValueError("adults only: minor terms refused in R-rated mode")
    return {"rating": rating, "provider": provider, "model": model,
            "publish": "never automatic; Jero tier"}

def template(rating):
    base = ("Jero Terminal chapter. Characters are adults. "
            "Keep canon names, places and continuity.")
    if rating == "r_rated":
        return base + (" Adult R-rated branch, local only. Explicit "
                       "adult themes allowed between adult characters; "
                       "no minors, ever. This branch never publishes "
                       "without Jero's explicit tap.")
    return base + " Canon rating; keep it publishable."

def propose_edit(root, rating, chapter, text, provider="local",
                 model="heretic"):
    check_route(rating, provider, model, text)
    target = branch_dir(root, rating) / chapter
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, "utf-8")
    return {"path": str(target), "rating": rating,
            "branch": "canon" if rating == "canon" else "r-rated (local)",
            "published": False}
