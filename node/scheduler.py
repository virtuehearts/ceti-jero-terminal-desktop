"""Persisted scheduler: interval / daily / weekly, missed-run collapse.

Schedules are data, not authority: creating, changing, or deleting a
schedule is a Mya-tier signed `schedule` job through the node layer.
When a schedule comes due, the worker proposes the templated job as a
normal signed envelope — approval tiers still apply to the work itself.
Missed repetitions collapse to one catch-up run (like v0.3 research),
never a burst.
"""

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KINDS = ("interval", "daily", "weekly")


def _parse_time(text):
    hh, mm = text.split(":")
    return int(hh), int(mm)


def next_run_after(spec, after):
    """Next fire time (epoch) strictly after `after`."""
    kind = spec["kind"]
    if kind == "interval":
        every = int(spec["every_seconds"])
        if every <= 0:
            raise ValueError("every_seconds must be positive")
        anchor = int(spec.get("anchor", after))
        if after < anchor:
            return anchor
        steps = (after - anchor) // every + 1
        return anchor + steps * every
    tz = ZoneInfo(spec.get("tz") or "UTC")
    dt = datetime.fromtimestamp(after, tz=tz)
    hh, mm = _parse_time(spec["time"])
    # First fold only. Spring gaps advance by the offset change.
    cand = dt.replace(hour=hh, minute=mm, second=0, microsecond=0, fold=0)
    if kind == "daily":
        if cand.timestamp() <= after:
            cand += timedelta(days=1)
        return int(cand.timestamp())
    if kind == "weekly":
        dow = int(spec["dow"])  # Monday=0 .. Sunday=6, in spec tz
        delta = (dow - cand.weekday()) % 7
        cand += timedelta(days=delta)
        if cand.timestamp() <= after:
            cand += timedelta(days=7)
        return int(cand.timestamp())
    raise ValueError(f"unknown schedule kind {kind!r}")


def make_schedule(name, kind, job, every_seconds=None, time_hhmm=None,
                  dow=None, now=None, enabled=True, tz="America/Toronto"):
    now = int(time.time() if now is None else now)
    spec = {"name": name, "kind": kind, "job": job, "enabled": enabled,
            "created_at": now, "last_run": None}
    if kind == "interval":
        spec["every_seconds"] = int(every_seconds)
        spec["anchor"] = now
    elif kind in ("daily", "weekly"):
        spec["time"] = time_hhmm
        spec["tz"] = tz or "America/Toronto"
        if kind == "weekly":
            spec["dow"] = int(dow)
    else:
        raise ValueError(f"unknown schedule kind {kind!r}")
    spec["next_run"] = next_run_after(spec, now)
    return spec


class Scheduler:
    """JSON-persisted schedule list with a tick() for the worker loop."""

    def __init__(self, path):
        self.path = Path(path)
        self.schedules = []
        if self.path.exists():
            self.schedules = json.loads(self.path.read_text("utf-8"))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.schedules, indent=2, sort_keys=True) + "\n",
            "utf-8")

    def add(self, spec):
        if any(s["name"] == spec["name"] for s in self.schedules):
            raise ValueError(f"schedule {spec['name']!r} already exists")
        self.schedules.append(spec)
        self.save()
        return spec

    def remove(self, name):
        before = len(self.schedules)
        self.schedules = [s for s in self.schedules if s["name"] != name]
        if len(self.schedules) == before:
            raise ValueError(f"no schedule {name!r}")
        self.save()

    def peek_due(self, now=None):
        """Due runs without advancing/persisting anything (dry-run)."""
        now = int(time.time() if now is None else now)
        due = []
        for spec in self.schedules:
            if not spec.get("enabled", True) or spec["next_run"] > now:
                continue
            missed, nxt = 0, spec["next_run"]
            while nxt <= now:
                missed += 1
                nxt = next_run_after(spec, nxt)
            due.append({"schedule": spec["name"], "missed": missed,
                        "job": spec["job"]})
        return due

    def tick(self, now=None, dry_run=False):
        """Return due runs, collapsing missed repetitions to one each.

        Each due entry: {schedule, missed, job}. Advances next_run past
        `now` and persists, so a sleeping laptop wakes to one catch-up
        per schedule, not a burst."""
        if dry_run:
            return self.peek_due(now=now)
        now = int(time.time() if now is None else now)
        due = []
        for spec in self.schedules:
            if not spec.get("enabled", True):
                continue
            if spec["next_run"] > now:
                continue
            missed = 0
            nxt = spec["next_run"]
            while nxt <= now:
                missed += 1
                nxt = next_run_after(spec, nxt)
            spec["last_run"] = now
            spec["next_run"] = nxt
            due.append({"schedule": spec["name"], "missed": missed,
                        "job": spec["job"]})
        if due:
            self.save()
        return due

    def upcoming(self, limit=5):
        rows = [s for s in self.schedules if s.get("enabled", True)]
        rows.sort(key=lambda s: s["next_run"])
        return [{"name": s["name"], "kind": s["kind"],
                 "next_run": s["next_run"]} for s in rows[:limit]]

# --- Grok build round (0.11.7): natural-language schedules ---------
# Minimal deterministic parser (no model): "every 30 minutes research
# X", "daily at 09:00 render Y", "weekly monday 08:30 research Z".
# Emits schedule data only; signing/tiering happen in the node layer.
# Protected verbs are refused here so a schedule can never smuggle
# publish/spend/destructive work past owner-only policy.
import re as _re

_PROTECTED_WORDS = ("publish", "spend", "pay", "delete", "destroy",
                    "wipe", "push", "merge")
_DOW = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
        "friday": 4, "saturday": 5, "sunday": 6}
_UNITS = {"minute": 60, "minutes": 60, "hour": 3600, "hours": 3600,
          "day": 86400, "days": 86400}


def parse_natural(text):
    raw = " ".join(str(text or "").split())
    low = raw.lower()
    if not raw:
        raise ValueError("empty schedule text")
    hit = [w for w in _PROTECTED_WORDS
           if _re.search(rf"\b{w}\b", low)]
    if hit:
        raise ValueError(
            f"protected action {hit[0]!r} cannot be scheduled; "
            "owner-only work is never scheduled")
    m = _re.match(r"every\s+(\d+)\s+(minutes?|hours?|days?)\s+(.+)",
                  low)
    if m:
        every = int(m.group(1)) * _UNITS[m.group(2)]
        if every < 300:
            raise ValueError("interval schedules run at most every "
                             "5 minutes")
        if every > 7 * 86400:
            raise ValueError("interval schedule too long (max 7 days)")
        return {"kind": "interval", "every_seconds": every,
                "goal": m.group(3).strip(), "name": m.group(3)[:48]}
    m = _re.match(r"daily\s+at\s+(\d{1,2}):(\d{2})\s+(.+)", low)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh > 23 or mm > 59:
            raise ValueError("bad time of day")
        return {"kind": "daily", "time": f"{hh:02d}:{mm:02d}",
                "goal": m.group(3).strip(), "name": m.group(3)[:48]}
    m = _re.match(r"weekly\s+(\w+)\s+(?:at\s+)?(\d{1,2}):(\d{2})"
                  r"\s+(.+)", low)
    if m and m.group(1) in _DOW:
        hh, mm = int(m.group(2)), int(m.group(3))
        if hh > 23 or mm > 59:
            raise ValueError("bad time of day")
        return {"kind": "weekly", "dow": _DOW[m.group(1)],
                "time": f"{hh:02d}:{mm:02d}",
                "goal": m.group(4).strip(), "name": m.group(4)[:48]}
    raise ValueError("could not parse schedule; try 'every 30 minutes "
                     "<goal>', 'daily at 09:00 <goal>', or 'weekly "
                     "monday 08:30 <goal>'")
