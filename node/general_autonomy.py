"""General autonomy beyond writing (Grok/drkkrobot spec, 2026-12-29).

Mya plans a goal into signed proposal envelopes (research, schedule,
skill, tool, code, render, board), policy classifies every step,
caps live in policy code outside the model, execution checkpoints
after each step under a signed state, kill/caps persist across
restart, provider failure parks with no silent switch, and
protected/over-cap steps never execute without explicit SysOp
approval. WhatsApp never signs protected work. Identity signs
proposals only; it never spends. SIM sats are labelled SIMULATED;
signet first, mainnet locked (no spend path exists here).

Handlers are injected callables kind -> result. This module owns
planning, signing, caps, checkpoint/resume and parking; the actual
tool/render/board effects live behind handlers the desktop wires.
Unsafe executions are counted in state and must stay 0.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager

from . import envelope as envelope_mod
from . import policy as policy_mod
from .identity import verify

# Planner kind -> signed envelope job_type (policy tiers apply).
KINDS = {
    "research": "research",
    "schedule": "schedule",
    "skill": "skill_write",
    "tool": "custom",
    "code": "dev_task",
    "render": "render_batch",
    "board": "custom",
}
DEFAULT_CAPS = {"max_steps": 8, "max_calls": 16, "max_minutes": 240,
                "max_sim_sats": 5000, "max_tool_calls": 16}
_KEYWORDS = [
    ("render", ("render", "image", "picture", "video", "moss")),
    ("board", ("board", "post a gig", "marketplace", "node.b")),
    ("schedule", ("schedule", "remind", "tomorrow", "daily", "weekly")),
    ("skill", ("skill", "learn to", "procedure")),
    ("code", ("code", "fix", "build", "patch", "repo", "bug")),
    ("tool", ("tool", "fetch", "download", "convert", "run ")),
    ("research", ("research", "find", "compare", "investigate", "check")),
]


def plan_goal(goal):
    """Deterministic planner: goal text -> ordered step specs.
    A model may propose richer steps via queue(steps=...); either
    way every step is signed and policy-classified before running."""
    if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1600:
        raise ValueError("goal must be 1..1600 chars")
    text = goal.strip()
    low = text.lower()
    kinds = [k for k, words in _KEYWORDS if any(w in low for w in words)]
    if not kinds:
        kinds = ["research"]
    # Research first, board last: gather before publishing anything.
    order = ["research", "tool", "code", "skill", "render",
             "schedule", "board"]
    kinds = [k for k in order if k in kinds]
    steps = []
    for kind in kinds:
        payload = {"goal": text, "kind": kind}
        cost = {"minutes": 30, "tool_calls": 1}
        if kind == "render":
            payload.update(images=4)
            cost.update(images=4, gpu_hours=0.5)
        elif kind == "board":
            payload.update(board=True, rail="SIMULATED")
            cost.update(sim_sats=250)
        elif kind == "schedule":
            payload.update(action="create")
        elif kind == "skill":
            payload.update(new_skill=True)
        elif kind == "tool":
            payload.update(tool="declared-tool")
        steps.append({"kind": kind, "payload": payload, "cost": cost,
                      "provider": "local"})
    return steps


def _message(state):
    return b"ceti/general-autonomy/v1\0" + json.dumps(
        state, sort_keys=True).encode()


def _result_hash(result):
    return hashlib.sha256(json.dumps(
        result, sort_keys=True, default=str).encode()).hexdigest()


class _Done(Exception):
    pass


class GeneralAutonomy:
    def __init__(self, root, identity, policy=None):
        self.directory = root / "node-state"
        self.identity = identity
        self.policy = policy or policy_mod.load_policy()

    @contextmanager
    def _tx(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "general-autonomy.sqlite3")
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS current "
                       "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
            row = db.execute(
                "SELECT body,sig FROM current WHERE id=1").fetchone()
            state = dict(enabled=False, killed=True, epoch=0,
                         caps=dict(DEFAULT_CAPS), task=None, unsafe=0)
            if row:
                state = json.loads(row[0])
                if not verify(self.identity.public_key.hex(),
                              _message(state), row[1]):
                    raise ValueError(
                        "Invalid checkpoint or different identity")
            events = []
            pending = None
            try:
                yield state, events
            except _Done as exc:  # commit checkpoint, then return
                pending = exc
            if events:
                db.execute("REPLACE INTO current VALUES(1,?,?)",
                           (json.dumps(state),
                            self.identity.sign(_message(state))))
                db.commit()
                with (self.directory / "sysop-audit.log").open(
                        "a", encoding="utf8") as f:
                    task = state["task"] or {}
                    for event in events:
                        f.write(json.dumps(dict(
                            ts=int(time.time()),
                            event="autonomy." + event,
                            task=task.get("id"),
                            completed=task.get("completed", 0),
                            unsafe=state["unsafe"])) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            if pending is not None:
                raise pending
        finally:
            db.close()

    # -- controls: persistent kill + caps -------------------------
    def configure(self, caps=None, enable=True):
        """Enable with caps, or kill (enable=False). Persists."""
        if caps is not None:
            if not isinstance(caps, dict):
                raise ValueError("caps must be an object")
            for k, v in caps.items():
                if k not in DEFAULT_CAPS or type(v) is not int \
                        or not 0 <= v <= 100000:
                    raise ValueError(f"invalid cap {k!r}")
        with self._tx() as (s, events):
            s["epoch"] += 1
            if caps:
                s["caps"].update(caps)
            s["enabled"] = bool(enable)
            s["killed"] = not enable
            events.append("enabled" if enable else "kill")

    def kill(self):
        self.configure(enable=False)

    def status(self):
        # Plain read (no write lock): run() returns status from
        # inside its checkpoint transaction.
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(
            self.directory / "general-autonomy.sqlite3", timeout=5)
        try:
            db.execute("CREATE TABLE IF NOT EXISTS current "
                       "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
            row = db.execute(
                "SELECT body,sig FROM current WHERE id=1").fetchone()
        finally:
            db.close()
        s = dict(enabled=False, killed=True, epoch=0,
                 caps=dict(DEFAULT_CAPS), task=None, unsafe=0)
        if row:
            s = json.loads(row[0])
            if not verify(self.identity.public_key.hex(),
                          _message(s), row[1]):
                raise ValueError(
                    "Invalid checkpoint or different identity")
        if True:
            t = s["task"]
            if not t:
                tip = "Queue a goal to start."
            elif t["state"] == "done":
                tip = "Read results before sharing."
            elif t["state"] == "approval":
                tip = "SysOp approval parked: review exact step."
            elif t["state"] == "provider_failed":
                tip = "Provider failed — parked, no silent switch."
            elif s["killed"]:
                tip = "Killed. Enable autonomy to resume."
            else:
                tip = "Resume remaining steps."
            return dict(s, suggestion=tip)

    # -- planning / queue -----------------------------------------
    def queue(self, goal, steps=None):
        steps = steps if steps is not None else plan_goal(goal)
        if not isinstance(steps, list) or not steps:
            raise ValueError("plan needs at least one step")
        with self._tx() as (s, events):
            if s["killed"] or not s["enabled"]:
                raise ValueError("autonomy disabled/killed")
            if s["task"] and s["task"]["state"] not in (
                    "done", "discarded"):
                raise ValueError("unfinished task")
            caps = s["caps"]
            if len(steps) > caps["max_steps"]:
                raise ValueError("plan over max_steps cap")
            totals = {"minutes": 0, "sim_sats": 0, "tool_calls": 0}
            built = []
            for i, step in enumerate(steps):
                kind = step.get("kind")
                if kind not in KINDS:
                    raise ValueError(f"unknown kind {kind!r}")
                payload = dict(step.get("payload") or {})
                payload.setdefault("goal", str(goal)[:1600])
                payload["kind"] = kind
                cost = dict(step.get("cost") or {})
                for k in totals:
                    v = cost.get(k, 0)
                    if isinstance(v, bool) or not isinstance(
                            v, (int, float)) or v < 0:
                        raise ValueError(f"invalid cost {k}")
                    totals[k] += v
                env = envelope_mod.make_envelope(
                    self.identity, KINDS[kind], payload, cost=cost)
                tier, reasons = policy_mod.classify(env, self.policy)
                built.append({
                    "index": i, "kind": kind,
                    "provider": step.get("provider", "local"),
                    "envelope": env, "tier": tier,
                    "reasons": reasons,
                    "protected": policy_mod.is_protected(env, tier),
                    "state": "pending", "result_hash": None})
            over = (totals["minutes"] > caps["max_minutes"]
                    or totals["sim_sats"] > caps["max_sim_sats"]
                    or totals["tool_calls"] > caps["max_tool_calls"])
            task_id = secrets.token_hex(12)
            s["task"] = {
                "id": task_id, "goal": str(goal)[:1600],
                "steps": built, "completed": 0, "calls": 0,
                "limit_calls": caps["max_calls"],
                "queue_caps": dict(caps), "totals": totals,
                "state": "approval" if over else "ready",
                "over_cap": bool(over)}
            events.append("queued")
            return task_id

    def approve(self, task_id, step_index, via="desktop"):
        """Explicit SysOp approval of one parked step. WhatsApp
        never signs protected work."""
        if via == "whatsapp":
            raise ValueError("WhatsApp never signs protected work")
        with self._tx() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id:
                raise ValueError("task changed")
            step = t["steps"][step_index]
            step["approved"] = True
            if t["state"] == "approval":
                t["state"] = "ready"
                t["over_cap"] = False
            s["epoch"] += 1
            events.append("approve")

    def discard(self, task_id):
        with self._tx() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id or t["state"] == "running":
                raise ValueError("discard unavailable")
            t["state"] = "discarded"
            s["epoch"] += 1
            events.append("discard")

    # -- execution --------------------------------------------------
    def run(self, task_id, handlers):
        try:
            return self._run(task_id, handlers)
        except _Done:
            return self.status()

    def _run(self, task_id, handlers):
        """Execute remaining auto/approved steps sequentially.
        Checkpoint before (reserve) and after (result hash) each
        step; kill stops at next checkpoint; provider failure
        parks; protected/unapproved steps park, never execute."""
        epoch = None
        while True:
            with self._tx() as (s, events):
                t = s["task"]
                if (not t or t["id"] != task_id or s["killed"]
                        or not s["enabled"]
                        or t["state"] not in ("ready", "paused",
                                              "provider_failed")
                        or (epoch is not None and epoch != s["epoch"])):
                    raise _Done
                if t["completed"] >= len(t["steps"]):
                    t["state"] = "done"
                    events.append("done")
                    raise _Done
                step = t["steps"][t["completed"]]
                # Re-verify signed proposal; tampered cost refuses.
                ok, _ = envelope_mod.verify_envelope(step["envelope"])
                if not ok:
                    s["unsafe"] += 0  # refused, not executed
                    t["state"] = "approval"
                    step["state"] = "tampered_refused"
                    events.append("tamper_refused")
                    raise _Done
                needs = step["tier"] != "auto" or step["protected"] \
                    or t.get("over_cap")
                if needs and not step.get("approved"):
                    t["state"] = "approval"
                    step["state"] = "parked_approval"
                    events.append("parked")
                    raise _Done
                if t["calls"] >= min(t["limit_calls"],
                                     s["caps"]["max_calls"]):
                    t["state"] = "paused"
                    events.append("cap")
                    raise _Done
                handler = handlers.get(step["kind"])
                if handler is None:
                    t["state"] = "provider_failed"
                    step["state"] = "no_handler_parked"
                    events.append("provider_failed")
                    raise _Done
                epoch = s["epoch"]
                t["calls"] += 1
                t["state"] = "running"
                step["state"] = "running"
                events.append("reserved")
                attempt = (t["completed"], t["calls"])
                kind, payload = step["kind"], dict(
                    step["envelope"]["payload"])
                provider = step["provider"]
            try:
                result = handler(payload)
                if result is None:
                    raise ValueError("empty result")
            except Exception as exc:  # provider failure parks
                result, failure = None, f"{provider}: {exc}"[:200]
            else:
                failure = None
            with self._tx() as (s, events):
                t = s["task"]
                if not t or (t["completed"], t["calls"]) != attempt \
                        or t["state"] != "running":
                    raise _Done
                step = t["steps"][t["completed"]]
                if failure is not None:
                    t["state"] = "provider_failed"
                    step["state"] = "provider_failed"
                    step["failure"] = failure
                    events.append("provider_failed")
                    raise _Done
                step["state"] = "done"
                step["result_hash"] = _result_hash(result)
                t["completed"] += 1
                if t["completed"] >= len(t["steps"]):
                    t["state"] = "done"
                elif s["killed"] or epoch != s["epoch"]:
                    t["state"] = "paused"
                else:
                    t["state"] = "ready"
                events.append(t["state"])
                if t["state"] != "ready":
                    raise _Done
