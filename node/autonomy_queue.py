"""Persistent, caller-ticked queue for general autonomy.

Scheduling grants no authority: every occurrence becomes a normal signed
general-autonomy task and passes the same approval, cap, claim and stop checks.
"""
import copy
import json
import secrets
import sqlite3
import time

from .autonomy_stop import require_desktop
from .general_autonomy import KINDS, plan_goal, _guard_payload, _digest
from .identity import verify
from .scheduler import make_schedule, next_run_after

MAX_ENTRIES = 200
TERMINAL = ("done", "discarded", "invalid")


def _message(state):
    return b"ceti/autonomy-queue/v1\x00" + json.dumps(state, sort_keys=True).encode()


class AutonomyQueue:
    def __init__(self, autonomy):
        self.a = autonomy
        self.directory = autonomy.directory
        self.path = self.directory / "autonomy-queue.sqlite3"

    def _load(self):
        if not self.path.exists():
            return {"entries": []}
        db = sqlite3.connect(self.path, timeout=15)
        try:
            found = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='current'"
            ).fetchone()
            row = db.execute("SELECT body,sig FROM current WHERE id=1").fetchone() \
                if found else None
        finally:
            db.close()
        if row is None:
            return {"entries": []}
        state = json.loads(row[0])
        if not verify(self.a.identity.public_key.hex(), _message(state), row[1]):
            raise ValueError("Invalid autonomy queue or different identity")
        return state

    def _save(self, state):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS current "
                           "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
                db.execute("REPLACE INTO current VALUES(1,?,?)",
                           (json.dumps(state), self.a.identity.sign(_message(state))))
        finally:
            db.close()

    def _locked(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "autonomy-queue-lease.sqlite3",
                             timeout=0)
        try:
            db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            db.close()
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                return None
            raise
        return db

    @staticmethod
    def _unlock(db):
        try:
            db.rollback()
        finally:
            db.close()

    def _mutate(self, fn):
        lock = self._locked()
        if lock is None:
            raise ValueError("autonomy queue is busy")
        try:
            state = self._load()
            result = fn(state)
            self._save(state)
            return result
        finally:
            self._unlock(lock)

    def entries(self):
        return copy.deepcopy(self._load()["entries"])

    def add(self, key, goal, steps=None, *, due_at=None, schedule=None, now=None, thinking=None):
        """Add a unique caller-supplied key. Repeating a key never adds work."""
        if not isinstance(key, str) or not 1 <= len(key) <= 120:
            raise ValueError("queue key must be 1..120 chars")
        now = int(time.time() if now is None else now)
        planned = plan_goal(goal) if steps is None else copy.deepcopy(steps)
        if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1600:
            raise ValueError("goal must be 1..1600 chars")
        if not isinstance(planned, list) or not planned:
            raise ValueError("plan needs at least one step")
        for step in planned:
            if not isinstance(step, dict) or step.get("kind") not in KINDS:
                raise ValueError("unknown queue step")
            payload = step.get("payload") or {}
            if not isinstance(payload, dict):
                raise ValueError("payload must be an object")
            _guard_payload(payload)
            if step.get("cost") is not None:
                if not isinstance(step["cost"], dict):
                    raise ValueError("cost must be an object")
                _guard_payload(step["cost"])
            if step["kind"] == "board":
                if payload.get("rail", "SIMULATED") != "SIMULATED":
                    raise ValueError("only SIMULATED rail is allowed")
                payload = dict(payload, board=True, rail="SIMULATED",
                               simulation_label="SIMULATED")
                step["payload"] = payload
        spec = None
        if schedule is not None:
            if not isinstance(schedule, dict) or schedule.get("kind") not in (
                    "interval", "daily", "weekly"):
                raise ValueError("invalid schedule")
            allowed = {"kind", "every_seconds", "time", "dow"}
            if set(schedule) - allowed:
                raise ValueError("invalid schedule fields")
            spec = make_schedule(
                key, schedule["kind"], {},
                every_seconds=schedule.get("every_seconds"),
                time_hhmm=schedule.get("time"), dow=schedule.get("dow"), now=now)
            spec.pop("job", None)
        if due_at is not None and (type(due_at) is not int or due_at < 0):
            raise ValueError("invalid due time")
        entry = dict(
            key=key, goal=goal, steps=planned, schedule=spec,
            due_at=(spec["next_run"] if spec else now if due_at is None else due_at),
            state="waiting", task_id=None, occurrences=0,
            fingerprint=_digest(dict(goal=goal, steps=planned, schedule=schedule)))

        if thinking is not None:
            entry["thinking"] = copy.deepcopy(thinking)

        def insert(state):
            for old in state["entries"]:
                if old["key"] == key:
                    if old["fingerprint"] != entry["fingerprint"]:
                        raise ValueError("queue key already used for different work")
                    return copy.deepcopy(old)
            if len(state["entries"]) >= MAX_ENTRIES:
                raise ValueError("autonomy queue is full")
            state["entries"].append(entry)
            return copy.deepcopy(entry)
        return self._mutate(insert)

    def cancel(self, key, *, channel=None):
        """Cancel future occurrences. An active task needs normal task review."""
        require_desktop(self.a.approval_channel if channel is None else channel)

        def change(state):
            for e in state["entries"]:
                if e["key"] == key:
                    if e["state"] not in ("waiting",):
                        raise ValueError("only waiting entries can be cancelled")
                    e["state"] = "discarded"
                    return
            raise ValueError("unknown queue entry")
        self._mutate(change)

    def resolve(self, key, expected, *, channel=None):
        """Reviewed dismissal of a held entry after checking the task history."""
        require_desktop(self.a.approval_channel if channel is None else channel)

        def change(state):
            for e in state["entries"]:
                if e["key"] == key:
                    if e != expected or e["state"] not in ("held", "active"):
                        raise ValueError("queue entry changed or not held")
                    task = self.a.status()["task"]
                    if task and task["id"] == e["task_id"] \
                            and task["state"] not in ("done", "discarded"):
                        raise ValueError("finish or discard the underlying task first")
                    e["state"] = "discarded"
                    return
            raise ValueError("unknown queue entry")
        self._mutate(change)

    @staticmethod
    def _next(entry, now):
        spec = entry["schedule"]
        if not spec:
            entry["state"] = "done"
            return
        entry["due_at"] = next_run_after(spec, now)
        entry["state"] = "waiting"
        entry["task_id"] = None

    def _sync(self, state, now):
        task = self.a._read_state()["task"]
        for e in state["entries"]:
            if e["state"] not in ("starting", "active", "held"):
                continue
            if task and task["id"] == e["task_id"]:
                if task["state"] == "done":
                    self._next(e, now)
                elif task["state"] == "discarded":
                    # Discarding an occurrence cancels the remaining schedule
                    # unless the owner creates a new entry.
                    e["state"] = "discarded"
                else:
                    e["state"] = "active" if e["state"] == "active" else "held"
            else:
                e["state"] = "held"

    def tick(self, handlers, *, now=None):
        """Start at most one due occurrence. Never replay an interrupted one."""
        lock = self._locked()
        if lock is None:
            return {"skipped": "queue busy"}
        try:
            now = int(time.time() if now is None else now)
            shared = self.a.shared.read()
            local = self.a._read_state()
            if shared["stopped"] or self.a._disabled(local, shared):
                return {"skipped": "autonomy stopped"}
            state = self._load()
            self._sync(state, now)
            self._save(state)
            task = local["task"]
            if task and task["state"] not in ("done", "discarded"):
                return {"skipped": "unfinished task", "task_id": task["id"]}
            if any(e["state"] in ("starting", "active", "held")
                   for e in state["entries"]):
                return {"skipped": "queue entry needs review"}

            due = [e for e in state["entries"]
                   if e["state"] == "waiting" and e["due_at"] <= now]
            if not due:
                return {"skipped": "nothing due"}
            e = min(due, key=lambda item: item["due_at"])
            task_id = secrets.token_hex(12)
            e.update(state="starting", task_id=task_id,
                     occurrences=e["occurrences"] + 1)
            self._save(state)  # durable before creating or executing the task

            try:
                current = self.a.shared.read()
                if current["stopped"] or current["stops"] != shared["stops"]:
                    raise ValueError("autonomy stopped")
                memory = self.a._recall(e["goal"])
                with self.a._tx() as (s, events):
                    self.a._queue(s, events, e["goal"], copy.deepcopy(e["steps"]),
                                  "desktop", memory, requested_id=task_id)
                    if e.get("thinking"):
                        task = s["task"]
                        task["thinking"] = copy.deepcopy(e["thinking"])
                        for name, value in task["thinking"]["plan"]["frozen_caps"].items():
                            task["queue_caps"][name] = min(value, task["queue_caps"].get(name, value))
            except ValueError as exc:
                # No handler has run. Keep the entry for inspection.
                existing = self.a._read_state()["task"]
                if existing and existing["id"] == task_id:
                    e["state"] = "held"
                else:
                    e["state"] = "invalid"
                e["error"] = str(exc)[:200]
                self._save(state)
                return {"key": e["key"], "state": e["state"]}

            e["state"] = "active"
            self._save(state)
            current = self.a.shared.read()
            if not current["stopped"] and current["stops"] == shared["stops"]:
                self.a.run(task_id, handlers)
            self._sync(state, now)
            self._save(state)
            return {"key": e["key"], "task_id": task_id, "state": e["state"]}
        finally:
            self._unlock(lock)
