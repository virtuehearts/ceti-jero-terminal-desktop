"""Desktop-only writing runs. Fixed steps, no tool interpretation or wallet access."""
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager

from .autonomy_stop import SharedStop, require_desktop
from .identity import verify

STEPS = ("Outline a response", "Draft the response", "Check the draft and return the final text")
ROUTES = ("NVIDIA local", "AMD local", "OpenRouter free")
CLOUD = ROUTES[-1]


def _message(state):
    return b"ceti/writing/v1\0" + json.dumps(state, sort_keys=True).encode()


class Writing:
    def __init__(self, root, identity, memory=None):
        self.directory = root / "node-state"
        self.identity = identity
        self.shared = SharedStop(root, identity)
        self.memory = memory

    @contextmanager
    def transaction(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "writing.sqlite3")
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS current (id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
            row = db.execute("SELECT body,sig FROM current WHERE id=1").fetchone()
            state = dict(enabled=False, cap=4, epoch=0, task=None)
            if row:
                state = json.loads(row[0])
                if not verify(self.identity.public_key.hex(), _message(state), row[1]):
                    raise ValueError("Invalid checkpoint or different identity")
            events = []
            yield state, events
            if events:
                db.execute("REPLACE INTO current VALUES(1,?,?)",
                           (json.dumps(state), self.identity.sign(_message(state))))
                db.commit()
                # A disk error must never roll back an emergency stop.
                with (self.directory / "sysop-audit.log").open("a", encoding="utf8") as f:
                    task = state["task"] or {}
                    for event in events:
                        f.write(json.dumps(dict(ts=int(time.time()), event="writing."+event,
                                                cap=state["cap"], task=task.get("id"),
                                                route=task.get("route"), calls=task.get("calls"),
                                                completed=len(task.get("answers", [])))) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
        finally:
            db.close()

    def status(self):
        with self.transaction() as (s, _):
            if self.shared.blocked(s):
                s["enabled"] = False
            t = s["task"]
            if not t or t["state"] == "discarded":
                tip = "Queue a brief to start." if s["enabled"] else "Choose a call limit and enable writing."
            elif t["state"] == "done":
                tip = "Read the final text before sharing."
            elif t["state"] == "review stopped result":
                tip = "Stopped during the final call. Review and accept or discard the saved text."
            elif t["state"] == "running":
                tip = "Call reserved. If interrupted, review before retrying."
            elif t["state"] == "approval":
                tip = "Review the cloud destination before sending."
            elif not s["enabled"]:
                tip = "Stopped. Enable writing to resume."
            elif t["calls"] >= min(t["limit"], s["cap"]):
                tip = "Call budget exhausted. No automatic extension."
            elif t["state"] == "provider unavailable":
                tip = "Check " + t["route"] + " before retrying."
            else:
                tip = STEPS[len(t["answers"])]
            return dict(s, suggestion=tip)

    def configure(self, cap=None, channel=None):
        if cap is not None and (type(cap) is not int or not 1 <= cap <= 8):
            raise ValueError("Expected 1 to 8 calls")
        if cap is None:
            self.shared.stop()
        else:
            require_desktop(channel)
        with self.transaction() as (s, events):
            s["epoch"] += 1
            s["enabled"] = cap is not None
            if cap is not None:
                s["cap"] = cap
                self.shared.enable_loop(s, channel)
            events.append("enabled" if s["enabled"] else "stop")

    def queue(self, route, brief):
        if route not in ROUTES or not isinstance(brief, str) or not 1 <= len(brief.strip()) <= 1600:
            raise ValueError("Invalid route or brief")
        memory = []
        if self.memory is not None:
            from .autonomy_memory import bounded_recall
            memory = bounded_recall(self.memory, brief)
        with self.transaction() as (s, events):
            if not s["enabled"] or self.shared.blocked(s) or s["task"] and s["task"]["state"] not in ("done", "discarded"):
                raise ValueError("Disabled or unfinished")
            task_id = secrets.token_hex(12)
            s["task"] = dict(id=task_id, route=route, brief=brief.strip(), calls=0,
                             limit=s["cap"], answers=[], state="approval" if route == CLOUD else "ready")
            if memory:
                s["task"]["memory"] = memory
            events.append("queued")
            return task_id

    def review(self, task_id, expected, action):
        """Only after a native desktop confirmation for this exact snapshot."""
        with self.transaction() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id or t != expected:
                raise ValueError("Task changed")
            if action == "approve" and t["state"] == "approval":
                t["state"] = "ready"
                t["cloud_consent"] = True
            elif action == "recover" and t["state"] == "running":
                t["state"] = "paused"
            elif action == "accept" and t["state"] == "review stopped result":
                t["state"] = "done"
            elif action == "discard" and t["state"] != "running":
                t["state"] = "discarded"
                t["answers"] = []
                t["brief"] = ""
                t.pop("memory", None)
            else:
                raise ValueError("Review unavailable")
            s["epoch"] += 1
            events.append(action)

    def run(self, task_id, generate):
        """One reservation per attempt. Never resume an ambiguous call automatically."""
        epoch = None
        stop_generation = None
        while True:
            with self.transaction() as (s, events):
                t = s["task"]
                shared = self.shared.read()
                if (not t or t["id"] != task_id or not s["enabled"]
                        or self.shared.blocked(s, shared)
                        or stop_generation is not None and stop_generation != shared["stops"]
                        or t["state"] not in ("ready", "paused", "provider unavailable")
                        or t["route"] == CLOUD and not t.get("cloud_consent")
                        or epoch is not None and epoch != s["epoch"]):
                    return
                if t["calls"] >= min(t["limit"], s["cap"]):
                    events.append("cap")
                    return
                epoch = s["epoch"]
                stop_generation = shared["stops"]
                t["calls"] += 1
                t["state"] = "running"
                events.append("reserved")
                attempt = t["calls"]
                messages = [dict(role="system", content=STEPS[len(t["answers"])] +
                                 ". Return text only. No tools or external actions."),
                            dict(role="user", content=t["brief"])]
                if t.get("memory"):
                    from .autonomy_memory import memory_message
                    messages.insert(1, memory_message(t["memory"]))
                if t["answers"]:
                    messages.append(dict(role="user", content="Previous work:\n" + t["answers"][-1]))
            try:
                answer = generate(t["route"], messages)
                if not isinstance(answer, str) or not 1 <= len(answer.strip()) <= 12000:
                    raise ValueError("Invalid response")
            except Exception:
                answer = None
            with self.transaction() as (s, events):
                t = s["task"]
                if not t or (t["id"], t["calls"], t["state"]) != (task_id, attempt, "running"):
                    return  # superseded by explicit recovery
                shared = self.shared.read()
                stopped = (epoch != s["epoch"] or not s["enabled"]
                           or shared["stops"] != stop_generation)
                if answer is None:
                    t["state"] = "provider unavailable"
                else:
                    t["answers"].append(answer)
                    t["state"] = ("done" if len(t["answers"]) == len(STEPS) else
                                  "paused" if stopped else "ready")
                    if stopped and len(t["answers"]) == len(STEPS):
                        t["state"] = "review stopped result"
                events.append(t["state"])
                if t["state"] != "ready":
                    return
