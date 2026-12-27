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
    dt = datetime.fromtimestamp(after, tz=timezone.utc)
    hh, mm = _parse_time(spec["time"])
    cand = dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if kind == "daily":
        if cand.timestamp() <= after:
            cand += timedelta(days=1)
        return int(cand.timestamp())
    if kind == "weekly":
        dow = int(spec["dow"])  # Monday=0 .. Sunday=6, UTC
        delta = (dow - cand.weekday()) % 7
        cand += timedelta(days=delta)
        if cand.timestamp() <= after:
            cand += timedelta(days=7)
        return int(cand.timestamp())
    raise ValueError(f"unknown schedule kind {kind!r}")


def make_schedule(name, kind, job, every_seconds=None, time_hhmm=None,
                  dow=None, now=None, enabled=True):
    now = int(time.time() if now is None else now)
    spec = {"name": name, "kind": kind, "job": job, "enabled": enabled,
            "created_at": now, "last_run": None}
    if kind == "interval":
        spec["every_seconds"] = int(every_seconds)
        spec["anchor"] = now
    elif kind in ("daily", "weekly"):
        spec["time"] = time_hhmm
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
