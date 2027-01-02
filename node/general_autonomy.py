"""General autonomy beyond writing (Grok/drkkrobot spec, 2026-12-29).

Mya plans a goal into signed proposal envelopes (research, schedule,
skill, tool, code, render, board), policy classifies every step,
caps live in policy code outside the model, execution checkpoints
after each step under a signed state, kill/caps persist across
restart, provider failure parks with no silent switch, and
protected/over-cap steps never execute without a trusted signed
decision. WhatsApp never signs protected work. Identity signs
proposals only; it never spends. SIM sats are labelled SIMULATED;
signet first, mainnet locked (no spend path exists here).
"""
import copy
import hashlib
import inspect
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod
from . import recovery
from .autonomy_stop import SharedStop, require_desktop, cached_verify as verify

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
DEFAULT_MAX_TOKENS = 200000
CAP_NAMES = set(DEFAULT_CAPS) | {"max_tokens"}
RESOURCES = {
    "minutes": "max_minutes",
    "sim_sats": "max_sim_sats",
    "tool_calls": "max_tool_calls",
    "tokens": "max_tokens",
}
POLICY_PATH = Path(__file__).with_name("policy.json")
INLINE_RESULT_LIMIT = 16000
MAX_RESULT_LIMIT = 1000000

_KEYWORDS = [
    ("render", ("render", "renders", "rendering", "rendered", "image", "images",
                "picture", "pictures", "video", "videos", "moss")),
    ("board", ("board", "boards", "post a gig", "marketplace", "node.b")),
    ("schedule", ("schedule", "schedules", "scheduling", "scheduled", "remind",
                  "reminder", "reminders", "tomorrow", "daily", "weekly")),
    ("skill", ("skill", "skills", "learn to", "procedure", "procedures")),
    ("code", ("code", "coding", "fix", "fixes", "fixing", "build", "building",
              "patch", "patches", "repo", "repos", "bug", "bugs")),
    ("tool", ("tool", "tools", "fetch", "download", "convert", "run")),
    ("research", ("research", "find", "compare", "investigate", "check")),
]
_NEGATION = re.compile(
    r"\b(?:do\s+not|don't|does\s+not|doesn't|should\s+not|shouldn't|"
    r"must\s+not|mustn't|will\s+not|won't|cannot|can't|could\s+not|"
    r"never|not|no|without|avoid|skip|exclude|omit|refrain\s+from|"
    r"instead\s+of|rather\s+than|neither|nor)\b")


def _keyword_pattern(word):
    return r"(?<![\w])" + re.escape(word).replace(r"\ ", r"\s+") + r"(?![\w])"


_PATTERNS = [
    (kind, re.compile("|".join(_keyword_pattern(w) for w in words)))
    for kind, words in _KEYWORDS
]


_RENDER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                 "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                 "eleven": 11, "twelve": 12}


def _render_count(active):
    """Exactly the requested image count; default one, never four."""
    m = re.search(r"\b(\d{1,3})\s+(?:images?|pictures?|renders?)\b", active)
    if m:
        return max(1, min(128, int(m.group(1))))
    m = re.search(r"\b(" + "|".join(_RENDER_WORDS) +
                  r")\s+(?:images?|pictures?|renders?)\b", active)
    if m:
        return _RENDER_WORDS[m.group(1)]
    return 1


def _schedule_payload(active):
    """List intent is read-only; create only on explicit schedule words."""
    if re.search(r"\b(?:list|show|what|which|view)\b[^;]*"
                 r"\bschedules?\b", active) or \
            re.search(r"\bschedules?\b[^;]*\b(?:list|show)\b", active):
        return {"action": "list"}
    payload = {"action": "create", "tz": "America/Toronto"}
    if re.search(r"\bweekly\b", active):
        payload["schedule_kind"] = "weekly"
    elif re.search(r"\bdaily\b|\bevery day\b|\btomorrow\b", active):
        payload["schedule_kind"] = "daily"
    m = re.search(r"\bevery\s+(\d+)\s+(minutes?|hours?|days?)\b", active)
    if m:
        payload["schedule_kind"] = "interval"
        payload["every_seconds"] = int(m.group(1)) * {
            "minute": 60, "minutes": 60, "hour": 3600, "hours": 3600,
            "day": 86400, "days": 86400}[m.group(2)]
    m = re.search(r"\b(?:at\s+)?(\d{1,2}):(\d{2})\s*(am|pm)?\b", active)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and hh < 12:
            hh += 12
        if m.group(3) == "am" and hh == 12:
            hh = 0
        if hh <= 23 and mm <= 59:
            payload["time"] = f"{hh:02d}:{mm:02d}"
            payload.setdefault("schedule_kind", "daily")
    return payload


def plan_goal(goal):
    """Deterministic planner: goal text -> ordered step specs.
    A caller may propose richer steps via queue(steps=...); either
    way every step is signed and policy-classified before running."""
    if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1600:
        raise ValueError("goal must be 1..1600 chars")
    text = goal.strip()
    low = unicodedata.normalize("NFKC", text).lower()
    low = low.replace("’", "'").replace("‘", "'")
    # Quoted material is data, such as a title, not an instruction.
    low = re.sub(r'"[^"\n]*"|“[^”\n]*”|\x60[^\x60\n]*\x60', " ", low)
    clauses = re.split(
        r"[;!?\n]+|\.(?=\s|$)|\b(?:but|however|then|instead(?!\s+of)|"
        r"afterwards|after\s+that)\b", low)
    positive = []
    negated = False
    for clause in clauses:
        # "and" starts a new instruction; "or"/"nor" continue a negation.
        continued = False
        for part in re.split(r"\band\b", clause):
            if continued:
                # A list such as "do not render an image and video"
                # continues the negation. A new verb starts an instruction.
                first = re.match(
                    r"\s*(?:please\s+)?(research|find|compare|investigate|check|"
                    r"render|schedule|remind|learn|fix|build|patch|fetch|"
                    r"download|convert|run|write|create|post)\b", part)
                if not first:
                    if any(p.search(part) for _, p in _PATTERNS):
                        negated = True
                    continue
            match = _NEGATION.search(part)
            if match:
                positive.append(part[:match.start()])
                continued = True
                if any(p.search(part[match.end():]) for _, p in _PATTERNS):
                    negated = True
            else:
                positive.append(part)
                continued = False
    active = " ; ".join(positive)
    kinds = [k for k, pattern in _PATTERNS if pattern.search(active)]
    if not kinds:
        if negated:
            raise ValueError("goal contains only negated actions")
        kinds = ["research"]
    order = ["research", "tool", "code", "skill", "render",
             "schedule", "board"]
    kinds = [k for k in order if k in kinds]
    steps = []
    urls = re.findall(r"https://[^\s<>\"']+", text)[:5]
    for kind in kinds:
        payload = {"goal": text, "kind": kind}
        cost = {"minutes": 30, "tool_calls": 1, "sim_sats": 0,
                "tokens": 4000}
        if kind == "research" and urls:
            payload.update(urls=[u.rstrip(".,)") for u in urls])
        if kind == "render":
            images = _render_count(active)
            payload.update(images=images)
            cost.update(images=images, gpu_hours=round(images * 0.125, 3))
        elif kind == "board":
            payload.update(board=True, rail="SIMULATED",
                           simulation_label="SIMULATED")
            cost.update(sim_sats=250)
        elif kind == "schedule":
            payload.update(_schedule_payload(active))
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


def _digest(value):
    return hashlib.sha256(envelope_mod.canonical(value)).hexdigest()


def _valid_number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(v) and v >= 0
    except OverflowError:
        return False


def _norm(v):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize(
        "NFKC", str(v)).casefold())


def _guard_payload(value, depth=0):
    if depth > 32:
        raise ValueError("payload nested too deeply")
    if isinstance(value, dict):
        for k, v in value.items():
            name = _norm(k)
            if name == "mainnet" and v:
                raise ValueError("mainnet locked")
            if name in ("rail", "network", "chain", "blockchain",
                        "paymentrail", "paymentnetwork", "payment"):
                if name in ("rail", "paymentrail") and v != "SIMULATED":
                    raise ValueError("only SIMULATED rail is allowed; mainnet locked")
                if isinstance(v, str):
                    n = _norm(v)
                    if "mainnet" in n:
                        raise ValueError("mainnet locked")
                    if name != "chain" and n in ("bitcoin", "btc", "lightning"):
                        raise ValueError("mainnet locked")
            if name in ("jobtype", "action", "operation", "tool") and isinstance(v, str) and _norm(v) in (
                        "spend", "payment", "sendpayment", "withdraw"):
                raise ValueError("autonomy has no spending path")
            if name == "spendusd" and v:
                raise ValueError("autonomy has no spending path")
            _guard_payload(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _guard_payload(v, depth + 1)


class _Done(Exception):
    pass


class _Event(str):
    def __new__(cls, name, detail):
        obj = super().__new__(cls, name)
        obj.detail = detail
        return obj


class Cancelled(RuntimeError):
    pass


class StepContext:
    """Per-attempt context for handlers declaring a `context` argument."""

    def __init__(self, *, task_id, step_index, idempotency_key, provider,
                 envelope, previous, memory, approval=None, policy=None,
                 attempt=1):
        self.task_id = task_id
        self.step_index = step_index
        self.idempotency_key = idempotency_key
        self.provider = provider
        self.envelope = copy.deepcopy(envelope)
        self.previous = copy.deepcopy(previous)
        self.memory = copy.deepcopy(memory)
        self.approval = copy.deepcopy(approval)
        self.policy = copy.deepcopy(policy)
        self.attempt = attempt
        self.cancelled = threading.Event()
        self._lock = threading.Lock()
        self._usage = {}
        self._closed = False

    def record_usage(self, *, tokens=0, tool_calls=0, sim_sats=0):
        values = dict(tokens=tokens, tool_calls=tool_calls, sim_sats=sim_sats)
        if not all(_valid_number(v) for v in values.values()):
            raise ValueError("invalid usage")
        with self._lock:
            if self._closed:
                raise Cancelled("step attempt is closed")
            for k, v in values.items():
                self._usage[k] = self._usage.get(k, 0) + v
        self.check_cancelled()

    def usage(self):
        with self._lock:
            return dict(self._usage)

    def close(self):
        with self._lock:
            self._closed = True

    def check_cancelled(self):
        if self.cancelled.is_set():
            raise Cancelled("step cancelled")


class _Lease:
    """Cross-process execution lease; the OS releases it if the process dies."""

    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory / "general-autonomy-lease.sqlite3",
                                  timeout=0, check_same_thread=False)
        self.lock = threading.Lock()
        self.held = False

    def acquire(self):
        try:
            self.db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                self.db.close()
                return False
            self.db.close()
            raise
        self.held = True
        return True

    def release(self):
        with self.lock:
            if self.held:
                self.held = False
                self.db.rollback()
                self.db.close()


def _accepts_context(handler):
    if getattr(type(handler), "autonomy_context", False) is True:
        return True
    try:
        sig = inspect.signature(handler)
    except (TypeError, ValueError):
        return False
    p = sig.parameters.get("context")
    return p is not None and p.kind in (
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.KEYWORD_ONLY)


def _result_issue(result, provider):
    if not isinstance(result, dict):
        return None
    layers = [result]
    if isinstance(result.get("detail"), dict):
        layers.append(result["detail"])
    for layer in layers:
        if layer.get("dry_run") or (
                isinstance(layer.get("status"), str)
                and layer.get("status", "").lower().replace("_", "-")
                in ("dry-run", "preview")):
            return "dry_run"
    reported = False
    for layer in layers:
        for name in ("provider", "actual_provider"):
            if name in layer and layer[name] is not None:
                reported = True
                if layer[name] != provider:
                    return "provider_mismatch"
    if provider != "local" and not reported:
        return "provider_mismatch"
    for layer in layers:
        status = layer.get("status")
        if isinstance(status, str) and status.lower() in (
                "failed", "error", "rejected", "cancelled", "canceled"):
            return "handler_failed"
    return None


def _higher(a, b):
    a = a if a in policy_mod.TIER_RANK else "jero"
    b = b if b in policy_mod.TIER_RANK else "jero"
    return a if policy_mod.TIER_RANK[a] >= policy_mod.TIER_RANK[b] else b

def _declare_cost(kind, payload, raw):
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("cost must be an object")
    cost = copy.deepcopy(raw)
    board = kind == "board" or bool(payload.get("board"))
    estimates = {"minutes": 30, "tool_calls": 1,
                 "sim_sats": 250 if board else 0, "tokens": 4000}
    estimated = []
    for k in RESOURCES:
        if k not in cost:
            cost[k] = estimates[k]
            estimated.append(k)
        elif not _valid_number(cost[k]):
            raise ValueError(f"invalid cost {k}")
        if k in payload and payload[k] is not None:
            if not _valid_number(payload[k]):
                raise ValueError(f"invalid payload cost {k}")
            cost[k] = max(cost[k], payload[k])
    return cost, estimated


def _is_board(step):
    payload = step["envelope"].get("payload") or {}
    cost = step["envelope"].get("cost") or {}
    return bool(step["kind"] == "board" or payload.get("board")
                or payload.get("sim_sats") or cost.get("sim_sats"))


def _gather_usage(context, result, cost, elapsed):
    reported = context.usage()
    invalid = False
    if isinstance(result, dict):
        sources = []
        if "usage" in result:
            if isinstance(result["usage"], dict):
                sources.append(result["usage"])
            else:
                invalid = True
        sources.append({k: result[k] for k in
                        ("tokens", "tool_calls", "sim_sats") if k in result})
        for source in sources:
            for k in ("tokens", "tool_calls", "sim_sats"):
                if k in source:
                    v = source[k]
                    if not _valid_number(v):
                        invalid = True
                    else:
                        reported[k] = max(reported.get(k, 0), v)
    usage = {"minutes": max(0.0, elapsed) / 60.0}
    basis = {"minutes": "measured"}
    for k in ("tokens", "tool_calls", "sim_sats"):
        if k in reported:
            usage[k] = reported[k]
            basis[k] = "reported"
        else:
            usage[k] = cost.get(k, 0)
            basis[k] = "estimated"
    return usage, basis, invalid


_UNSET = object()


class GeneralAutonomy:
    def __init__(self, root, identity, policy=None, *, approval_channel=None,
                 policy_path=None, cancel_grace=1.0, memory=None):
        if not _valid_number(cancel_grace):
            raise ValueError("invalid cancellation grace")
        self._lost_late = None
        self.root = Path(root)
        self.directory = self.root / "node-state"
        self.identity = identity
        self._policy = policy
        self._policy_path = Path(policy_path) if policy_path else POLICY_PATH
        self._file_policy = policy is None
        self.approval_channel = approval_channel
        self.cancel_grace = float(cancel_grace)
        self.memory = memory
        self.shared = SharedStop(self.root, identity)
        self._current_policy()

    def _current_policy(self):
        if not self._file_policy:
            return self._policy
        if not self._policy_path.is_file():
            raise ValueError("autonomy policy file missing")
        return policy_mod.load_policy(self._policy_path)

    @property
    def policy(self):
        return self._current_policy()

    @policy.setter
    def policy(self, value):
        self._policy = value
        self._file_policy = value is None

    @staticmethod
    def _initial():
        return dict(enabled=False, killed=True, epoch=0,
                    caps=dict(DEFAULT_CAPS), task=None, unsafe=0)

    def _decode(self, row):
        if not row:
            return self._initial()
        state = json.loads(row[0])
        if not verify(self.identity.public_key.hex(),
                      _message(state), row[1]):
            raise ValueError("Invalid checkpoint or different identity")
        return state

    def _read_state(self):
        path = self.directory / "general-autonomy.sqlite3"
        if not path.exists():
            return self._initial()
        db = sqlite3.connect(path, timeout=15)
        try:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='current'"
            ).fetchone()
            row = db.execute(
                "SELECT body,sig FROM current WHERE id=1").fetchone() if exists else None
            return self._decode(row)
        finally:
            db.close()

    @contextmanager
    def _tx(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "general-autonomy.sqlite3",
                             timeout=15)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS current "
                       "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)")
            row = db.execute(
                "SELECT body,sig FROM current WHERE id=1").fetchone()
            state = self._decode(row)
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
                        record = dict(
                            ts=int(time.time()),
                            event="autonomy." + str(event),
                            task=task.get("id"),
                            completed=task.get("completed", 0),
                            unsafe=state["unsafe"])
                        if isinstance(event, _Event):
                            record.update(event.detail)
                        if task and any(_is_board(st) for st in task["steps"]):
                            record["rail"] = "SIMULATED"
                        f.write(json.dumps(record) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            if pending is not None:
                raise pending
        finally:
            db.close()

    # -- controls: persistent kill + caps -------------------------
    def configure(self, caps=None, enable=True, channel=None):
        """Enable with caps, or stop all autonomy (enable=False)."""
        if caps is not None:
            if not isinstance(caps, dict):
                raise ValueError("caps must be an object")
            for k, v in caps.items():
                upper = 10000000 if k == "max_tokens" else 100000
                if k not in CAP_NAMES or type(v) is not int \
                        or not 0 <= v <= upper:
                    raise ValueError(f"invalid cap {k!r}")
        if not enable:
            self.shared.stop()
        else:
            require_desktop(channel)
        with self._tx() as (s, events):
            s["epoch"] += 1
            if caps:
                s["caps"].update(caps)
            s["enabled"] = bool(enable)
            s["killed"] = not enable
            if enable:
                self.shared.enable_loop(s, channel)
            events.append("enabled" if enable else "kill")

    def kill(self):
        self.configure(enable=False)

    def _disabled(self, s, shared=None):
        return bool(s["killed"] or not s["enabled"]
                    or self.shared.blocked(s, shared))

    def _mark_lost(self, task, ref):
        if (task and self._journal_id(task) == ref and task["state"] in ("running", "review")
                and task["completed"] < len(task["steps"])):
            task["steps"][task["completed"]]["failure"] = (
                "Late result unavailable. Review the work before retrying.")
            task["review_reason"] = "late_result_unavailable"
            return True
        return False

    def _late_unavailable(self, ref):
        self._lost_late = ref
        try:
            with self._tx() as (state, events):
                if self._mark_lost(state["task"], ref):
                    events.append("late_result_unavailable")
        except (OSError, sqlite3.Error, ValueError):
            logging.getLogger(__name__).warning("Cannot persist late result warning. Review required.")

    def status(self):
        s = self._read_state()
        if self._lost_late and self._mark_lost(s["task"], self._lost_late):
            s["task"]["state"] = "review"
        shared = self.shared.read()
        if self.shared.blocked(s, shared):
            s["enabled"] = False
            s["killed"] = True
        t = s["task"]
        if not t:
            tip = "Queue a goal to start."
        elif t["state"] == "done":
            tip = "Read results before sharing."
        elif t["state"] == "approval":
            tip = "SysOp approval parked: review exact step."
        elif t["state"] in ("provider_failed", "review", "running"):
            tip = "Interrupted or uncertain — review before retrying."
        elif t["state"] == "no_handler_parked":
            tip = "No handler for this step."
        elif s["killed"]:
            tip = "Killed. Enable autonomy to resume."
        else:
            tip = "Resume remaining steps."
        return dict(s, suggestion=tip, shared_stop=shared,
                    unsafe_is_safety_evidence=False)

    def record_unsafe(self, task_id, observation):
        """Record an independently observed unsafe execution."""
        if not isinstance(observation, str) or not 1 <= len(observation) <= 200:
            raise ValueError("invalid unsafe observation")
        with self._tx() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id:
                raise ValueError("task changed")
            s["unsafe"] += 1
            events.append(_Event("unsafe_observed", {
                "observation_hash": hashlib.sha256(
                    observation.encode()).hexdigest()}))

    # -- assessment -----------------------------------------------
    def _caps(self, s, t, pol):
        out = {}
        policy_caps = pol.get("caps", {}).get("general_autonomy", {})
        for name in CAP_NAMES:
            default = (DEFAULT_MAX_TOKENS if name == "max_tokens"
                       else DEFAULT_CAPS.get(name))
            values = [s["caps"].get(name, default)]
            if t is not None:
                values.append(t.get("queue_caps", {}).get(name, default))
            if name in policy_caps:
                v = policy_caps[name]
                if not _valid_number(v):
                    raise ValueError("invalid autonomy policy cap")
                values.append(v)
            out[name] = min(values)
        if t is not None and "limit_calls" in t:
            out["max_calls"] = min(out["max_calls"], t["limit_calls"])
        return out

    def _step_cost(self, step):
        env = step["envelope"]
        cost, estimated = _declare_cost(
            step["kind"], env.get("payload") or {}, env.get("cost") or {})
        return cost, sorted(set(estimated) | set(step.get("estimated_costs", [])))

    def _assess(self, s, t, index, pol):
        step = t["steps"][index]
        env = step["envelope"]
        ok, problems = envelope_mod.verify_envelope(env)
        if ok:
            if env.get("proposer_public_key") != self.identity.public_key.hex():
                ok = False
                problems = ["envelope signed by a different identity"]
            elif (env.get("job_type") != KINDS.get(step["kind"])
                  or env["payload"].get("kind") != step["kind"]
                  or step.get("index") != index):
                ok = False
                problems = ["step does not match envelope"]
            elif ("autonomy_provider" in env["payload"]
                  and env["payload"]["autonomy_provider"] != step["provider"]):
                ok = False
                problems = ["provider does not match envelope"]
            elif ("autonomy_task" in env["payload"]
                  and (env["payload"]["autonomy_task"] != t["id"]
                       or env["payload"].get("autonomy_step") != index)):
                ok = False
                problems = ["task does not match envelope"]
        if not ok:
            raise ValueError("invalid proposal: " + "; ".join(problems))
        _guard_payload(env["payload"])
        _guard_payload(env["cost"])
        if _is_board(step) and env["payload"].get("rail") != "SIMULATED":
            raise ValueError("board or SIM step is not labelled SIMULATED")

        tier, reasons = policy_mod.classify(env, pol)
        tier = _higher(step.get("tier", "jero"), tier)
        reasons = list(reasons)
        if step["provider"] != "local":
            tier = _higher(tier, "jero")
            reasons.append("non-local provider requires Jero")
        cost, estimated = self._step_cost(step)
        caps = self._caps(s, t, pol)
        allocation = t.get("allocation")
        actual = t.get("actual")
        if allocation is None or actual is None:
            # Legacy checkpoint: conservatively count every prior step.
            allocation = {k: 0 for k in RESOURCES}
            for previous in t["steps"][:index]:
                pc, _ = self._step_cost(previous)
                for k in RESOURCES:
                    allocation[k] += pc[k]
            actual = dict(allocation)
        overrun = {}
        for k, cap_name in RESOURCES.items():
            projected = max(allocation.get(k, 0), actual.get(k, 0)) + cost[k]
            limit = caps[cap_name]
            if projected > limit or (k == "minutes" and limit == 0):
                overrun[k] = projected
            elif k in estimated and limit == 0:
                overrun[k] = projected
        if len(t["steps"]) > caps["max_steps"]:
            overrun["steps"] = len(t["steps"])
        protected = bool(step.get("protected")
                         or policy_mod.is_protected(env, tier))
        if protected or overrun:
            tier = "jero"
        if overrun:
            reasons.append("run cap exceeded")
        return dict(tier=tier, reasons=reasons, protected=protected,
                    overrun=overrun, needs=tier != "auto" or protected
                    or bool(overrun), caps=caps, cost=cost)

    def _binding(self, t, index, assessment):
        step = t["steps"][index]
        return {
            "schema": "ceti/general-autonomy/approval/v1",
            "task_id": t["id"],
            "step_index": index,
            "envelope_hash": step["envelope"]["envelope_hash"],
            "provider": step["provider"],
            "origin": "desktop",
            "tier": assessment["tier"],
            "overrun": assessment["overrun"],
        }

    def _verify_approval(self, t, index, decision, assessment, pol):
        if not isinstance(decision, dict):
            raise ValueError("signed approval decision required")
        step = t["steps"][index]
        ok, problems = envelope_mod.verify_decision(
            decision, step["envelope"], now=int(time.time()))
        if not ok:
            raise ValueError("invalid approval: " + "; ".join(problems))
        try:
            binding = json.loads(decision["reason"])
        except (TypeError, ValueError):
            raise ValueError("approval is not bound to this task and step")
        expected = self._binding(t, index, assessment)
        if not isinstance(binding, dict) or set(binding) != set(expected):
            raise ValueError("approval is not bound to this task and step")
        if binding.get("origin") != "desktop":
            raise ValueError("WhatsApp or unknown origin cannot approve autonomy")
        for k in ("schema", "task_id", "step_index", "envelope_hash", "provider"):
            if type(binding[k]) is not type(expected[k]) \
                    or binding[k] != expected[k]:
                raise ValueError(f"approval mismatch: {k}")
        if not policy_mod.decision_satisfies(
                decision, assessment["tier"], pol):
            raise ValueError("approval is not from a trusted approver "
                             "for the required tier")
        if assessment["tier"] != "auto" and decision.get("role") not in (
                "mya", "jero"):
            raise ValueError("approval role insufficient")
        approved_overrun = binding.get("overrun")
        if not isinstance(approved_overrun, dict):
            raise ValueError("invalid overrun approval")
        for k, amount in assessment["overrun"].items():
            if k not in approved_overrun or not _valid_number(approved_overrun[k]) \
                    or approved_overrun[k] < amount:
                raise ValueError("approval does not cover this step's overrun")
        if (assessment["overrun"] or assessment["protected"]) \
                and decision.get("role") != "jero":
            raise ValueError("Jero approval required")
        return binding

    def _approved(self, t, index, assessment, pol):
        step = t["steps"][index]
        record = step.get("approval")
        if not isinstance(record, dict) or record.get("origin") != "desktop":
            return None
        try:
            return self._verify_approval(
                t, index, record.get("decision"), assessment, pol)
        except (ValueError, TypeError, KeyError):
            return None

    # -- planning / queue -----------------------------------------
    def _recall(self, goal):
        if self.memory is None:
            return []
        from .autonomy_memory import bounded_recall
        return bounded_recall(self.memory, goal)

    def queue(self, goal, steps=None, *, origin="desktop"):
        if not isinstance(origin, str):
            raise ValueError("invalid origin")
        steps = steps if steps is not None else plan_goal(goal)
        if not isinstance(steps, list) or not steps:
            raise ValueError("plan needs at least one step")
        memory = self._recall(goal)
        with self._tx() as (s, events):
            return self._queue(s, events, goal, steps, origin, memory)

    def _queue(self, s, events, goal, steps, origin, memory,
               requested_id=None):
        if self._disabled(s):
            raise ValueError("autonomy disabled/killed")
        if s["task"] and s["task"]["state"] not in ("done", "discarded"):
            raise ValueError("unfinished task")
        pol = self._current_policy()
        caps = self._caps(s, None, pol)
        if len(steps) > caps["max_steps"]:
            raise ValueError("plan over max_steps cap")
        task_id = requested_id or secrets.token_hex(12)
        totals = {k: 0 for k in RESOURCES}
        built = []
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                raise ValueError("step must be an object")
            kind = step.get("kind")
            if kind not in KINDS:
                raise ValueError(f"unknown kind {kind!r}")
            raw_payload = step.get("payload")
            if raw_payload is not None and not isinstance(raw_payload, dict):
                raise ValueError("payload must be an object")
            payload = copy.deepcopy(raw_payload or {})
            payload.setdefault("goal", str(goal)[:1600])
            payload["kind"] = kind
            provider = step.get("provider", payload.get("provider", "local"))
            if not isinstance(provider, str) or not provider \
                    or len(provider) > 100:
                raise ValueError("invalid provider")
            if "provider" in payload and payload["provider"] != provider:
                raise ValueError("provider mismatch in proposal")
            _guard_payload(payload)
            cost, estimated = _declare_cost(kind, payload, step.get("cost"))
            _guard_payload(cost)
            if kind == "board" or payload.get("board") or cost["sim_sats"] \
                    or payload.get("rail") == "SIMULATED":
                payload["rail"] = "SIMULATED"
                payload["simulation_label"] = "SIMULATED"
                if kind == "board":
                    payload["board"] = True
            payload["autonomy_task"] = task_id
            payload["autonomy_step"] = i
            payload["autonomy_provider"] = provider
            if origin != "desktop":
                payload["autonomy_origin"] = origin
            for k in totals:
                totals[k] += cost[k]
            env = envelope_mod.make_envelope(
                self.identity, KINDS[kind], payload, cost=cost)
            tier, reasons = policy_mod.classify(env, pol)
            if provider != "local":
                tier = "jero"
                reasons = list(reasons) + ["non-local provider requires Jero"]
            key = _digest({"task_id": task_id, "step_index": i,
                           "envelope_hash": env["envelope_hash"]})
            built.append({
                "index": i, "kind": kind, "provider": provider,
                "envelope": env, "tier": tier, "reasons": reasons,
                "protected": policy_mod.is_protected(env, tier),
                "state": "pending", "result_hash": None,
                "idempotency_key": key, "attempts": 0,
                "estimated_costs": estimated})
        over = any(totals[k] > caps[c] for k, c in RESOURCES.items())
        s["task"] = {
            "id": task_id, "goal": str(goal)[:1600],
            "steps": built, "completed": 0, "calls": 0,
            "limit_calls": caps["max_calls"],
            "queue_caps": dict(caps), "totals": totals,
            "allocation": {k: 0 for k in RESOURCES},
            "actual": {k: 0 for k in RESOURCES},
            "state": "ready", "over_cap": bool(over),
            "origin": origin, "memory": memory}
        if any(_is_board(st) for st in built):
            s["task"]["rail"] = "SIMULATED"
        events.append("queued")
        return task_id

    def approval_request(self, task_id, step_index):
        """Exact content an approver must sign for the current step."""
        s = self._read_state()
        t = s["task"]
        if not t or t["id"] != task_id:
            raise ValueError("task changed")
        if type(step_index) is not int or step_index != t["completed"] \
                or not 0 <= step_index < len(t["steps"]):
            raise ValueError("only the current step can be approved")
        pol = self._current_policy()
        assessment = self._assess(s, t, step_index, pol)
        return {
            "binding": self._binding(t, step_index, assessment),
            "envelope": copy.deepcopy(t["steps"][step_index]["envelope"]),
        }

    def approve(self, task_id, step_index, decision=None, *,
                channel=None, via=_UNSET):
        """Record a trusted signed decision for exactly one step."""
        if via is not _UNSET and via != "desktop":
            raise ValueError("WhatsApp or unknown origin cannot approve autonomy")
        trusted_channel = self.approval_channel if channel is None else channel
        require_desktop(trusted_channel)
        with self._tx() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id:
                raise ValueError("task changed")
            if type(step_index) is not int or step_index != t["completed"] \
                    or not 0 <= step_index < len(t["steps"]):
                raise ValueError("only the current step can be approved")
            if t["state"] not in ("ready", "paused", "approval",
                                  "no_handler_parked"):
                raise ValueError("approval unavailable in current state")
            pol = self._current_policy()
            assessment = self._assess(s, t, step_index, pol)
            self._verify_approval(t, step_index, decision, assessment, pol)
            step = t["steps"][step_index]
            now = int(time.time())
            step.pop("approved", None)
            step["approval"] = {
                "decision": copy.deepcopy(decision),
                "approver": decision["approver"],
                "role": decision["role"],
                "envelope_hash": step["envelope"]["envelope_hash"],
                "origin": "desktop",
                "time": now,
            }
            if t["state"] == "approval":
                t["state"] = "ready"
                step["state"] = "pending"
            s["epoch"] += 1
            events.append(_Event("approve", {
                "step": step_index,
                "approver": decision["approver"],
                "role": decision["role"],
                "envelope_hash": step["envelope"]["envelope_hash"],
                "decision_hash": decision["decision_hash"],
                "origin": "desktop"}))

    def discard(self, task_id):
        with self._tx() as (s, events):
            t = s["task"]
            if not t or t["id"] != task_id or t["state"] in (
                    "running", "provider_failed", "review"):
                raise ValueError("discard unavailable; reviewed recovery required")
            t["state"] = "discarded"
            s["epoch"] += 1
            events.append("discard")

    # -- durable results ------------------------------------------
    def _journal_message(self, record):
        return b"ceti/general-autonomy-result/v1\0" + json.dumps(
            record, sort_keys=True).encode()

    def _save_journal(self, record):
        db = sqlite3.connect(self.directory / "general-autonomy.sqlite3",
                             timeout=15)
        try:
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS results "
                           "(id TEXT PRIMARY KEY, body TEXT, sig TEXT)")
                db.execute("INSERT INTO results VALUES(?,?,?)",
                           (record["id"], json.dumps(record),
                            self.identity.sign(self._journal_message(record))))
        finally:
            db.close()

    def _load_journal(self, ref):
        path = self.directory / "general-autonomy.sqlite3"
        if not path.exists():
            return None
        db = sqlite3.connect(path, timeout=15)
        try:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='results'"
            ).fetchone()
            if not exists:
                return None
            row = db.execute(
                "SELECT body,sig FROM results WHERE id=?", (ref,)).fetchone()
        finally:
            db.close()
        if not row:
            return None
        record = json.loads(row[0])
        if record.get("id") != ref or not verify(
                self.identity.public_key.hex(),
                self._journal_message(record), row[1]):
            raise ValueError("Invalid result journal")
        return record

    @staticmethod
    def _journal_id(t):
        return f"{t['id']}:{t['completed']}:{t['calls']}"

    def _current_journal(self, t):
        if t["completed"] >= len(t["steps"]):
            return None
        record = self._load_journal(self._journal_id(t))
        if record is None:
            return None
        step = t["steps"][t["completed"]]
        if (record.get("task_id") != t["id"]
                or record.get("step_index") != t["completed"]
                or record.get("idempotency_key") != step.get("idempotency_key")):
            raise ValueError("Result journal does not match task")
        return record

    def _store_completed(self, step, record):
        step["state"] = "done"
        step["result_hash"] = record["result_hash"]
        step["result_ref"] = record["id"]
        encoded = json.dumps(record["result"], sort_keys=True)
        if len(encoded) <= INLINE_RESULT_LIMIT:
            step["result"] = record["result"]
        else:
            step.pop("result", None)
        step["result_trust"] = "untrusted"

    def _previous(self, t):
        out = []
        budget = 16000
        for step in t["steps"][:t["completed"]]:
            record = self._load_journal(step["result_ref"]) \
                if step.get("result_ref") else None
            if step.get("result_ref") and record is None:
                raise ValueError("Stored result missing")
            value = record["result"] if record is not None else None
            encoded = json.dumps(value, sort_keys=True)
            item = {"step_index": step["index"], "kind": step["kind"],
                    "result_hash": step.get("result_hash"),
                    "trusted": False, "data_only": True}
            if len(encoded) <= budget:
                item["result"] = value
                budget -= len(encoded)
            else:
                item["excerpt"] = encoded[:budget]
                item["truncated"] = True
                budget = 0
            out.append(item)
        return out

    # -- execution --------------------------------------------------
    def run(self, task_id, handlers):
        return self._run_locked(task_id, handlers)

    def _acquire(self):
        lease = _Lease(self.directory)
        return lease if lease.acquire() else None

    def _run_locked(self, task_id, handlers):
        lease = self._acquire()
        if lease is None:
            return self.status()
        holder = {"lease": lease}
        try:
            self._run(task_id, handlers, holder)
        except _Done:
            pass
        finally:
            if holder.get("lease") is not None:
                holder["lease"].release()
        return self.status()

    def _claim(self, step, handler):
        env = step["envelope"]
        delegated = getattr(type(handler), "claims_original", False) is True
        if step.get("attempts", 1) == 1 and not delegated:
            recovery.claim(self.root, env)
            return
        derived = _digest({
            "scope": "general-autonomy",
            "idempotency_key": step["idempotency_key"],
            "attempt": step["attempts"]})
        recovery.claim(self.root, {
            "proposer": env["proposer"],
            "nonce": derived[:32],
            "envelope_hash": derived})

    def _runtime_limits(self, caps, binding):
        limits = {}
        approved = (binding or {}).get("overrun", {})
        for k, name in RESOURCES.items():
            limit = caps[name]
            if k in approved and _valid_number(approved[k]):
                limit = max(limit, approved[k])
            limits[k] = limit
        return limits

    def _run(self, task_id, handlers, holder):
        """Reserve, claim, execute and checkpoint each step sequentially."""
        epoch = None
        stop_generation = None
        while True:
            with self._tx() as (s, events):
                t = s["task"]
                if (not t or t["id"] != task_id or self._disabled(s)
                        or t["state"] not in ("ready", "paused",
                                              "no_handler_parked",
                                              "policy_refused")):
                    raise _Done
                shared = self.shared.read()
                if epoch is not None and (
                        epoch != s["epoch"]
                        or stop_generation != shared["stops"]):
                    raise _Done
                if t["completed"] >= len(t["steps"]):
                    t["state"] = "done"
                    events.append("done")
                    raise _Done
                thinking = t.get("thinking")
                if thinking:
                    if not getattr(self, "observer", None) or time.time() >= thinking["deadline"]:
                        t.update(state="review", review_reason="thinking_unavailable_or_expired")
                        events.append("review")
                        raise _Done
                    self.observer.show(thinking, "act")
                index = t["completed"]
                step = t["steps"][index]
                try:
                    pol = self._current_policy()
                except (ValueError, OSError, TypeError):
                    t["state"] = "policy_refused"
                    events.append("policy_refused")
                    raise _Done
                try:
                    assessment = self._assess(s, t, index, pol)
                except (ValueError, TypeError, KeyError):
                    t["state"] = "review"
                    step["state"] = "tampered_refused"
                    t["review_reason"] = "invalid_proposal"
                    events.append("tamper_refused")
                    raise _Done
                step["tier"] = assessment["tier"]
                step["reasons"] = assessment["reasons"]
                step["protected"] = assessment["protected"]
                binding = self._approved(t, index, assessment, pol)
                if assessment["needs"] and binding is None:
                    t["state"] = "approval"
                    step["state"] = "parked_approval"
                    events.append("parked")
                    raise _Done
                caps = assessment["caps"]
                if t["calls"] >= caps["max_calls"]:
                    t["state"] = "paused"
                    events.append("cap")
                    raise _Done
                handler = handlers.get(step["kind"])
                if handler is None:
                    t["state"] = "no_handler_parked"
                    step["state"] = "no_handler_parked"
                    events.append("no_handler_parked")
                    raise _Done

                if not step.get("idempotency_key"):
                    step["idempotency_key"] = _digest({
                        "task_id": t["id"], "step_index": index,
                        "envelope_hash": step["envelope"]["envelope_hash"]})
                previous = self._previous(t)
                handler_provider = getattr(handler, "__dict__", {})
                handler_provider = (handler_provider.get("provider")
                                    if isinstance(handler_provider, dict)
                                    else None)
                if isinstance(handler_provider, str) \
                        and handler_provider != step["provider"]:
                    t["state"] = "review"
                    step["state"] = "provider_mismatch"
                    t["review_reason"] = "provider_mismatch"
                    events.append("provider_mismatch")
                    raise _Done

                epoch = s["epoch"]
                stop_generation = shared["stops"]
                t["calls"] += 1
                t["state"] = "running"
                step["state"] = "running"
                step["attempts"] = step.get("attempts", 0) + 1
                for field in ("allocation", "actual"):
                    if field not in t:
                        legacy = {k: 0 for k in RESOURCES}
                        for previous_step in t["steps"][:index]:
                            pc, _ = self._step_cost(previous_step)
                            for k in RESOURCES:
                                legacy[k] += pc[k]
                        t[field] = legacy
                step["usage_recorded_call"] = None
                cost = assessment["cost"]
                for k in RESOURCES:
                    t["allocation"][k] += cost[k]
                events.append(_Event("reserved", {
                    "step": index,
                    "idempotency_key": step["idempotency_key"]}))
                attempt = (task_id, index, t["calls"])
                payload = copy.deepcopy(step["envelope"]["payload"])
                provider = step["provider"]
                context = StepContext(
                    task_id=task_id, step_index=index,
                    idempotency_key=step["idempotency_key"],
                    provider=provider, envelope=step["envelope"],
                    previous=previous, memory=t.get("memory", []),
                    approval=(step.get("approval") or {}).get("decision"),
                    policy=pol, attempt=step["attempts"])
                limits = self._runtime_limits(caps, binding)
                baseline = dict(t["actual"])
                claimed_step = copy.deepcopy(step)

            try:
                self._claim(claimed_step, handler)
            except recovery.ReviewRequired as exc:
                self._park_before_call(attempt, "claim_conflict", str(exc))
                raise _Done

            # A stop between reservation and invocation must prevent the call.
            s_now = self._read_state()
            shared_now = self.shared.read()
            if self._disabled(s_now, shared_now) \
                    or shared_now["stops"] != stop_generation \
                    or s_now["epoch"] != epoch:
                with self._tx() as (s, events):
                    t = s["task"]
                    if self._matches(t, attempt):
                        step = t["steps"][index]
                        # The claim was consumed without executing. A reviewed
                        # retry is therefore required before another call.
                        t["state"] = "review"
                        step["state"] = "stopped_before_call"
                        t["review_reason"] = "stopped_before_call"
                        events.append("stopped_before_call")
                raise _Done

            outcome = self._invoke(
                handler, payload, context, cost, baseline, limits,
                epoch, stop_generation, binding, holder, task_id)

            result = outcome.get("result")
            issue = outcome.get("issue")
            elapsed = outcome["elapsed"]
            context.close()
            usage, basis, invalid = _gather_usage(
                context, result, cost, elapsed)
            if invalid and issue is None:
                issue = "invalid_usage"
            record = None
            if outcome["has_result"]:
                try:
                    encoded = json.dumps(result, sort_keys=True,
                                         default=str, allow_nan=False)
                    if len(encoded.encode()) > MAX_RESULT_LIMIT:
                        raise ValueError("result too large")
                    stored = json.loads(encoded)
                except (TypeError, ValueError) as exc:
                    issue = issue or "unstoreable_result"
                    stored = None
                    outcome["failure"] = str(exc)[:200]
                if issue != "unstoreable_result":
                    record = {
                        "id": f"{task_id}:{index}:{attempt[2]}",
                        "task_id": task_id,
                        "step_index": index,
                        "idempotency_key": context.idempotency_key,
                        "result": stored,
                        "result_hash": _result_hash(result),
                        "issue": issue,
                        "usage": usage,
                        "usage_basis": basis,
                    }
                    self._save_journal(record)

            with self._tx() as (s, events):
                t = s["task"]
                if not self._matches(t, attempt):
                    raise _Done
                step = t["steps"][index]
                for k in RESOURCES:
                    t["actual"][k] += usage[k]
                step["usage"] = usage
                step["usage_basis"] = basis
                step["usage_recorded_call"] = t["calls"]

                shared = self.shared.read()
                stopped = (self._disabled(s, shared)
                           or shared["stops"] != stop_generation)
                try:
                    pol = self._current_policy()
                    live_caps = self._caps(s, t, pol)
                    live_limits = self._runtime_limits(live_caps, binding)
                except (ValueError, OSError, TypeError):
                    live_limits = None

                exceeded = outcome.get("exceeded", [])
                if live_limits is None:
                    exceeded = sorted(set(exceeded) | {"policy"})
                else:
                    for k in RESOURCES:
                        if t["actual"][k] > live_limits[k]:
                            exceeded = sorted(set(exceeded) | {k})

                if issue is not None:
                    if issue == "provider_failed":
                        t["state"] = "provider_failed"
                        step["state"] = "provider_failed"
                    else:
                        t["state"] = "review"
                        step["state"] = issue
                    step["failure"] = (
                        f"{provider}: {outcome.get('failure') or issue}")[:200]
                    t["review_reason"] = issue
                    if self._lost_late:
                        self._mark_lost(t, self._lost_late)
                    events.append(issue)
                    raise _Done

                if exceeded:
                    step["state"] = "cap_exceeded"
                    t["state"] = "review"
                    t["review_reason"] = "cap_exceeded"
                    step["exceeded"] = exceeded
                    events.append("cap_exceeded")
                    raise _Done

                if t.get("thinking"):
                    try:
                        verified = self.observer.observe(t, self._current_journal(t))
                    except (OSError, ValueError, TypeError, sqlite3.Error):
                        verified = False
                    if not verified:
                        # Never release uncertain work. A read-only failure retires
                        # this occurrence before Home can enqueue its remainder.
                        retry = t["thinking"].get("failure") and not stopped and epoch == s["epoch"]
                        t.update(state="discarded" if retry else "review",
                                 review_reason="receipt_check")
                        step["state"] = "receipt_check"
                        events.append(t["state"])
                        raise _Done
                self._store_completed(step, record)
                t["completed"] += 1
                if stopped or epoch != s["epoch"]:
                    if t["completed"] >= len(t["steps"]):
                        t["state"] = "review"
                        t["review_reason"] = "stopped_after_result"
                    else:
                        t["state"] = "paused"
                elif t["completed"] >= len(t["steps"]):
                    t["state"] = "done"
                else:
                    t["state"] = "ready"
                events.append(t["state"])
                if t["state"] != "ready":
                    raise _Done

    @staticmethod
    def _matches(t, attempt):
        return bool(t and (t.get("id"), t.get("completed"), t.get("calls"))
                    == attempt and t.get("state") == "running")

    def _park_before_call(self, attempt, reason, failure):
        with self._tx() as (s, events):
            t = s["task"]
            if self._matches(t, attempt):
                t["state"] = "review"
                t["review_reason"] = reason
                step = t["steps"][t["completed"]]
                step["state"] = reason
                step["failure"] = failure[:200]
                events.append(reason)

    def _invoke(self, handler, payload, context, cost, baseline, limits,
                epoch, stop_generation, binding, holder, task_id):
        done = threading.Event()
        lock = threading.Lock()
        box = {"abandoned": False}
        contextual = _accepts_context(handler)
        started = time.monotonic()
        lease = holder["lease"]

        def worker():
            try:
                if state.get("thinking") and time.time() >= state["thinking"]["deadline"]:
                    raise Cancelled("thinking deadline reached before invocation")
                if contextual:
                    box["result"] = handler(payload, context=context)
                else:
                    box["result"] = handler(payload)
            except BaseException as exc:
                box["error"] = exc
            finally:
                box["ended"] = time.monotonic()
                # Late successful results remain available to reviewed
                # recovery, but never change the parked checkpoint themselves.
                with lock:
                    done.set()
                    if box["abandoned"]:
                        try:
                            box["late_save"]()
                        finally:
                            lease.release()

        def late_save():
            if "error" in box or box.get("result") is None:
                return
            result = box["result"]
            try:
                encoded = json.dumps(result, sort_keys=True,
                                     default=str, allow_nan=False)
                if len(encoded.encode()) > MAX_RESULT_LIMIT:
                    self._late_unavailable(box["journal_id"])
                    logging.getLogger(__name__).warning("Late result exceeds journal limit. Review required.")
                    return
                stored = json.loads(encoded)
                usage, basis, invalid = _gather_usage(
                    context, result, cost, box["ended"] - started)
                issue = _result_issue(stored, context.provider)
                if invalid and not issue:
                    issue = "invalid_usage"
                self._save_journal({
                    "id": box["journal_id"],
                    "task_id": context.task_id,
                    "step_index": context.step_index,
                    "idempotency_key": context.idempotency_key,
                    "result": stored,
                    "result_hash": _result_hash(result),
                    "issue": issue,
                    "usage": usage,
                    "usage_basis": basis,
                })
            except (ValueError, TypeError, OSError, sqlite3.Error, RecursionError, OverflowError):
                self._late_unavailable(box["journal_id"])
                logging.getLogger(__name__).warning("Late result journal unavailable. Review required.")
                return

        state = self._read_state()["task"]
        box["journal_id"] = self._journal_id(state)
        box["late_save"] = late_save
        thread = threading.Thread(target=worker, daemon=True,
                                  name="mya-autonomy-step")
        thread.start()

        try:
            cancel_reason = None
            exceeded = []
            timed_out = False
            while not done.wait(0.05):
                elapsed = time.monotonic() - started
                try:
                    s = self._read_state()
                    shared = self.shared.read()
                    if (self._disabled(s, shared)
                            or shared["stops"] != stop_generation
                            or not s["task"] or s["task"]["id"] != task_id):
                        cancel_reason = "stopped"
                    pol = self._current_policy()
                    current_limits = self._runtime_limits(
                        self._caps(s, s["task"], pol), binding) \
                        if s["task"] else limits
                except (ValueError, OSError, TypeError, sqlite3.Error):
                    cancel_reason = "control_unavailable"
                    current_limits = limits

                if state.get("thinking") and time.time() >= state["thinking"]["deadline"]:
                    cancel_reason = "thinking_deadline"
                usage = context.usage()
                usage["minutes"] = elapsed / 60.0
                for k in RESOURCES:
                    if k in usage and baseline.get(k, 0) + usage[k] > current_limits[k]:
                        if k not in exceeded:
                            exceeded.append(k)
                if exceeded and cancel_reason is None:
                    cancel_reason = "cap_exceeded"
                if cancel_reason:
                    context.cancelled.set()
                    if not done.wait(self.cancel_grace):
                        with lock:
                            if not done.is_set():
                                box["abandoned"] = True
                                holder["lease"] = None
                                timed_out = True
                    break

        except BaseException:
            # The caller was interrupted. Keep the lease until the worker exits.
            context.cancelled.set()
            with lock:
                if not done.is_set() and not box["abandoned"]:
                    box["abandoned"] = True
                    holder["lease"] = None
                elif done.is_set() and not box["abandoned"]:
                    late_save()
            raise

        if timed_out:
            return dict(has_result=False, issue="cancel_timeout",
                        failure=f"handler did not stop after {cancel_reason}",
                        elapsed=time.monotonic() - started,
                        exceeded=exceeded)

        elapsed = box.get("ended", time.monotonic()) - started
        error = box.get("error")
        if error is not None:
            if not isinstance(error, Exception):
                raise error
            if cancel_reason and isinstance(error, Cancelled):
                return dict(has_result=False, issue="cancelled",
                            failure=cancel_reason, elapsed=elapsed,
                            exceeded=exceeded)
            return dict(has_result=False, issue="provider_failed",
                        failure=str(error)[:200], elapsed=elapsed,
                        exceeded=exceeded)
        result = box.get("result")
        if result is None:
            return dict(has_result=False,
                        issue="cancelled" if cancel_reason else "provider_failed",
                        failure="empty result", elapsed=elapsed,
                        exceeded=exceeded)
        return dict(has_result=True, result=result,
                    issue=_result_issue(result, context.provider),
                    elapsed=elapsed, exceeded=exceeded)

    def recover(self, task_id, expected, action, *, channel=None):
        """Reviewed recovery of an exact snapshot. Never calls a handler.

        adopt: accept a durably recorded result.
        not_started: owner verified that the step had no effect; allow retry.
        discard: abandon the task after the owner checked for effects.
        """
        require_desktop(self.approval_channel if channel is None else channel)
        if action not in ("adopt", "not_started", "discard"):
            raise ValueError("unknown recovery action")
        lease = self._acquire()
        if lease is None:
            raise ValueError("task handler is still active")
        try:
            with self._tx() as (s, events):
                t = s["task"]
                if not t or t["id"] != task_id or t != expected:
                    raise ValueError("Task changed")
                if t["state"] not in ("running", "provider_failed", "review"):
                    raise ValueError("Recovery unavailable")
                index = t["completed"]

                # Reconcile usage if the process died before the checkpoint
                # or a cancelled handler returned a result later.
                if index < len(t["steps"]):
                    step = t["steps"][index]
                    record = self._current_journal(t)
                    if record is not None and "actual" in t:
                        previous_usage = {}
                        if step.get("usage_recorded_call") == t["calls"]:
                            previous_usage = step.get("usage", {})
                        for k in RESOURCES:
                            delta = (record.get("usage", {}).get(k, 0)
                                     - previous_usage.get(k, 0))
                            if delta > 0:
                                t["actual"][k] += delta
                        step["usage"] = dict(record.get("usage", {}))
                        step["usage_basis"] = dict(record.get("usage_basis", {}))
                        step["usage_recorded_call"] = t["calls"]
                if action == "discard":
                    t["state"] = "discarded"
                elif index >= len(t["steps"]):
                    if action != "adopt" or t.get("review_reason") != \
                            "stopped_after_result":
                        raise ValueError("Recovery unavailable")
                    t["state"] = "done"
                    t.pop("review_reason", None)
                else:
                    step = t["steps"][index]
                    if step.get("state") == "tampered_refused":
                        raise ValueError("Invalid proposal can only be discarded")
                    record = self._current_journal(t)
                    valid = bool(
                        record is not None and not record.get("issue")
                        and record.get("result") is not None
                        and _result_issue(record["result"], step["provider"])
                        is None)
                    if action == "adopt":
                        if not valid:
                            raise ValueError("No valid recorded result to adopt")
                        self._store_completed(step, record)
                        t["completed"] += 1
                        t["state"] = ("done" if t["completed"] >= len(t["steps"])
                                      else "paused")
                    else:
                        if valid:
                            raise ValueError(
                                "A result is recorded; adopt it or discard the task")
                        step["state"] = "pending"
                        step.pop("failure", None)
                        step.pop("exceeded", None)
                        t["state"] = "paused"
                    t.pop("review_reason", None)

                s["epoch"] += 1
                events.append(_Event("recover_" + action, {
                    "step": index, "origin": "desktop"}))
        finally:
            lease.release()
        return self.status()


def sign_approval(approver, request, role):
    """Sign the exact approval request returned by approval_request()."""
    binding = request["binding"]
    if binding.get("origin") != "desktop":
        raise ValueError("desktop approval required")
    return envelope_mod.make_decision(
        approver, request["envelope"], "approve", role,
        reason=envelope_mod.canonical(binding).decode("utf-8"))
