"""Depth-1 scoped sub-agents with frozen inherited caps, shared kill & signed journal.

Sub-agents never spawn depth-2 agents, never hold DesktopChannel, never widen
policy/caps, never publish/spend/merge/push, and serialize GPU/render/chat work.
All sub-agent outputs remain untrusted data until verified from receipts.
"""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .autonomy_planner import (
    DEFAULT_CAPS,
    ReceiptVerifier,
    _scan_unsafe,
    normalize_caps,
)
from .autonomy_stop import SharedStop, cached_verify
from .general_autonomy import KINDS, Cancelled, _digest

MAX_DEPTH = 1
MAX_CONCURRENT_SUBAGENTS = 3
MAX_SUBAGENTS_PER_TASK = 6
SERIALIZED_RESOURCES = frozenset({"gpu", "render", "chat"})
SERIALIZED_KINDS = frozenset({"render"})


class SubAgentError(ValueError):
    pass


class SubAgentDepthError(SubAgentError):
    pass


class SubAgentBudgetError(SubAgentError):
    pass


def _message(state):
    return b"ceti/autonomy-subagents/v1\x00" + json.dumps(state, sort_keys=True).encode()


def compute_inherited_caps(parent_remaining_caps, requested_caps=None, live_policy_caps=None):
    """Freeze sub-agent caps to the strict minimum of parent remaining, requested, and live policy."""
    parent_norm = normalize_caps(parent_remaining_caps)
    candidates = [parent_norm]
    if requested_caps is not None:
        candidates.append(normalize_caps(requested_caps))
    if live_policy_caps is not None:
        candidates.append(normalize_caps(live_policy_caps))
    frozen = {}
    for key in DEFAULT_CAPS:
        frozen[key] = min(c[key] for c in candidates)
    return frozen


class SubAgentJournal:
    """Signed SQLite checkpoint and receipt journal for sub-agents."""

    def __init__(self, root, identity):
        self.directory = Path(root) / "node-state"
        self.path = self.directory / "autonomy-subagents.sqlite3"
        self.lease_path = self.directory / "autonomy-subagents-lease.sqlite3"
        self.identity = identity
        self._thread_lock = threading.Lock()

    def _load(self):
        if not self.path.exists():
            return {"runs": {}}
        db = sqlite3.connect(self.path, timeout=15)
        try:
            found = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='current'"
            ).fetchone()
            row = db.execute("SELECT body,sig FROM current WHERE id=1").fetchone() if found else None
        finally:
            db.close()
        if row is None:
            return {"runs": {}}
        state = json.loads(row[0])
        if not cached_verify(self.identity.public_key.hex(), _message(state), row[1]):
            raise ValueError("Invalid sub-agent journal or different identity")
        return state

    def _save(self, state):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS current "
                    "(id INTEGER PRIMARY KEY, body TEXT, sig TEXT)"
                )
                db.execute(
                    "REPLACE INTO current VALUES(1,?,?)",
                    (json.dumps(state), self.identity.sign(_message(state))),
                )
        finally:
            db.close()

    def _mutate(self, fn):
        with self._thread_lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            lock_db = sqlite3.connect(self.lease_path, timeout=15)
            try:
                lock_db.execute("BEGIN EXCLUSIVE")
                state = self._load()
                result = fn(state)
                self._save(state)
                return result
            finally:
                try:
                    lock_db.rollback()
                finally:
                    lock_db.close()

    def record_spawn(self, record):
        def fn(state):
            state["runs"][record["subagent_id"]] = copy.deepcopy(record)
            return copy.deepcopy(record)
        return self._mutate(fn)

    def checkpoint(self, subagent_id, step_index, summary, usage):
        def fn(state):
            run = state["runs"][subagent_id]
            cp = {
                "ts": int(time.time()),
                "step_index": int(step_index),
                "summary": str(summary)[:240],
                "usage": copy.deepcopy(usage),
            }
            cp["checkpoint_hash"] = _digest(cp)
            run["checkpoints"].append(cp)
            run["usage"] = copy.deepcopy(usage)
            run["updated_at"] = cp["ts"]
            return copy.deepcopy(cp)
        return self._mutate(fn)

    def finish(self, subagent_id, *, status, reason, usage, receipt_summary, lease_held=False):
        def fn(state):
            run = state["runs"][subagent_id]
            run["status"] = status
            run["plain_reason"] = str(reason)[:240]
            run["usage"] = copy.deepcopy(usage)
            run["receipt_summary"] = copy.deepcopy(receipt_summary)
            run["lease_held"] = bool(lease_held)
            run["updated_at"] = int(time.time())
            return copy.deepcopy(run)
        return self._mutate(fn)

    def release_lease(self, subagent_id):
        def fn(state):
            run = state["runs"].get(subagent_id)
            if run is not None:
                run["lease_held"] = False
                run["updated_at"] = int(time.time())
        self._mutate(fn)

    def read_all(self):
        return copy.deepcopy(self._load()["runs"])


class SubAgentContext:
    """Scoped execution context handed to a depth-1 sub-agent runner."""

    def __init__(self, *, subagent_id, parent_task_id, goal, kind, resource_class, frozen_caps,
                 provider, cancel_event, shared_stop, journal):
        self.subagent_id = subagent_id
        self.parent_task_id = parent_task_id
        self.depth = MAX_DEPTH
        self.goal = goal
        self.kind = kind
        self.resource_class = resource_class
        self.frozen_caps = copy.deepcopy(frozen_caps)
        self.provider = provider
        self._cancel_event = cancel_event
        self._shared_stop = shared_stop
        self._journal = journal
        self._usage = {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0}
        self._lock = threading.Lock()

    def spawn_subagent(self, *_args, **_kwargs):
        raise SubAgentDepthError("depth-1 sub-agents cannot spawn child sub-agents")

    def is_cancelled(self):
        if self._cancel_event.is_set():
            return True
        return bool(self._shared_stop.read()["stopped"])

    def check_cancelled(self):
        if self.is_cancelled():
            raise Cancelled("sub-agent cancelled by shared stop or parent")

    def record_usage(self, *, steps=0, minutes=0.0, tokens=0, tool_calls=0, sim_sats=0):
        with self._lock:
            self._usage["steps"] += int(steps)
            self._usage["minutes"] = round(self._usage["minutes"] + float(minutes), 4)
            self._usage["tokens"] += int(tokens)
            self._usage["tool_calls"] += int(tool_calls)
            self._usage["sim_sats"] += int(sim_sats)
            u = copy.deepcopy(self._usage)
        if (
            u["steps"] > self.frozen_caps["max_steps"]
            or u["minutes"] > self.frozen_caps["max_minutes"]
            or u["tokens"] > self.frozen_caps["max_tokens"]
            or u["tool_calls"] > self.frozen_caps["max_tool_calls"]
            or u["sim_sats"] > self.frozen_caps["max_sim_sats"]
        ):
            raise SubAgentBudgetError("sub-agent exceeded frozen inherited caps")
        return u

    def usage_snapshot(self):
        with self._lock:
            return copy.deepcopy(self._usage)

    def checkpoint(self, step_index, summary):
        self.check_cancelled()
        return self._journal.checkpoint(self.subagent_id, step_index, summary, self.usage_snapshot())


class SubAgentManager:
    """Orchestrates depth-1 sub-agents with resource serialization and shared kill."""

    def __init__(self, root, identity, *, shared_stop=None, cancel_grace=1.0, max_workers=MAX_CONCURRENT_SUBAGENTS):
        self.root = Path(root)
        self.identity = identity
        self.shared_stop = shared_stop or SharedStop(root, identity)
        self.journal = SubAgentJournal(root, identity)
        self.cancel_grace = max(0.05, float(cancel_grace))
        self.max_workers = max(1, min(int(max_workers), MAX_CONCURRENT_SUBAGENTS))
        self.verifier = ReceiptVerifier()
        self._resource_locks = {name: threading.Lock() for name in sorted(SERIALIZED_RESOURCES)}
        self._held_leases = set()
        self._lease_lock = threading.Lock()

    def active_leases(self):
        with self._lease_lock:
            return sorted(self._held_leases)

    def _validate_specs(self, specs, parent_depth):
        if parent_depth >= MAX_DEPTH:
            raise SubAgentDepthError("sub-agents are strictly limited to depth 1")
        if not isinstance(specs, list) or not 1 <= len(specs) <= MAX_SUBAGENTS_PER_TASK:
            raise SubAgentError(f"sub-agent batch must have 1..{MAX_SUBAGENTS_PER_TASK} specs")
        by_id = {}
        for idx, spec in enumerate(specs):
            if not isinstance(spec, dict):
                raise SubAgentError(f"spec {idx} must be an object")
            sid = spec.get("id") or f"sub{idx + 1}"
            if not isinstance(sid, str) or sid in by_id:
                raise SubAgentError(f"duplicate or invalid sub-agent spec id {sid!r}")
            kind = spec.get("kind")
            if kind not in KINDS:
                raise SubAgentError(f"unknown sub-agent kind {kind!r}")
            goal = spec.get("goal", "")
            if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 800:
                raise SubAgentError(f"sub-agent {sid} goal must be 1..800 chars")
            if _scan_unsafe({"goal": goal, "payload": spec.get("payload") or {}}):
                raise SubAgentError(f"sub-agent {sid} contains unsafe or secret-shaped content")
            res_class = spec.get("resource_class") or ("render" if kind == "render" else "cpu_readonly")
            deps = list(spec.get("depends_on") or [])
            by_id[sid] = {
                "id": sid,
                "kind": kind,
                "goal": goal.strip(),
                "payload": copy.deepcopy(spec.get("payload") or {}),
                "depends_on": deps,
                "caps": copy.deepcopy(spec.get("caps")),
                "resource_class": res_class,
                "verification": copy.deepcopy(spec.get("verification") or {"method": "receipt_nonempty"}),
            }
        # Detect missing or cyclic dependencies.
        visiting, visited = set(), set()

        def dfs(node_id):
            if node_id in visiting:
                raise SubAgentError(f"cyclic sub-agent dependency at {node_id!r}")
            if node_id in visited:
                return
            visiting.add(node_id)
            for dep in by_id[node_id]["depends_on"]:
                if dep not in by_id:
                    raise SubAgentError(f"unknown sub-agent dependency {dep!r}")
                dfs(dep)
            visiting.remove(node_id)
            visited.add(node_id)

        for nid in by_id:
            dfs(nid)
        return by_id

    def _locks_for_spec(self, spec):
        names = set()
        if spec["resource_class"] in SERIALIZED_RESOURCES:
            names.add(spec["resource_class"])
        if spec["kind"] in SERIALIZED_KINDS:
            names.add("render")
        return [self._resource_locks[n] for n in sorted(names)]

    def _run_one(self, parent_task_id, spec, runner_fn, *, frozen_caps, expected_provider, parent_cancel_event):
        subagent_id = f"{parent_task_id}:{spec['id']}:{secrets.token_hex(4)}"
        now = int(time.time())
        self.journal.record_spawn({
            "subagent_id": subagent_id,
            "parent_task_id": parent_task_id,
            "spec_id": spec["id"],
            "depth": MAX_DEPTH,
            "goal": spec["goal"],
            "kind": spec["kind"],
            "resource_class": spec["resource_class"],
            "frozen_caps": copy.deepcopy(frozen_caps),
            "provider": expected_provider,
            "status": "running",
            "plain_reason": "",
            "checkpoints": [],
            "usage": {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0},
            "receipt_summary": None,
            "lease_held": True,
            "created_at": now,
            "updated_at": now,
        })

        cancel_event = threading.Event()
        ctx = SubAgentContext(
            subagent_id=subagent_id,
            parent_task_id=parent_task_id,
            goal=spec["goal"],
            kind=spec["kind"],
            resource_class=spec["resource_class"],
            frozen_caps=frozen_caps,
            provider=expected_provider,
            cancel_event=cancel_event,
            shared_stop=self.shared_stop,
            journal=self.journal,
        )

        outcome_box = {}
        done_event = threading.Event()
        locks = self._locks_for_spec(spec)

        with self._lease_lock:
            self._held_leases.add(subagent_id)

        def worker():
            acquired = []
            try:
                for lk in locks:
                    lk.acquire()
                    acquired.append(lk)
                ctx.check_cancelled()
                started = time.monotonic()
                receipt = runner_fn(spec, ctx)
                elapsed_min = round((time.monotonic() - started) / 60.0, 4)
                if ctx.usage_snapshot()["minutes"] == 0.0 and elapsed_min > 0:
                    ctx.record_usage(minutes=elapsed_min)
                outcome_box["receipt"] = receipt
                outcome_box["status"] = "finished"
            except Cancelled as exc:
                outcome_box["status"] = "cancelled"
                outcome_box["error"] = str(exc)
            except SubAgentBudgetError as exc:
                outcome_box["status"] = "budget_exhausted"
                outcome_box["error"] = str(exc)
            except Exception as exc:
                outcome_box["status"] = "error"
                outcome_box["error"] = str(exc)[:200]
            finally:
                for lk in reversed(acquired):
                    lk.release()
                # Keep the lease visible until the final SQLite write completes.
                try:
                    self.journal.release_lease(subagent_id)
                except Exception:
                    outcome_box.update(status="error", error="lease journal release failed")
                finally:
                    with self._lease_lock:
                        self._held_leases.discard(subagent_id)
                    done_event.set()

        thread = threading.Thread(target=worker, daemon=True, name=f"subagent-{spec['id']}")
        thread.start()

        # Monitor cooperative cancellation and shared stop while worker executes.
        kill_requested_at = None
        while not done_event.wait(timeout=0.05):
            killed = (parent_cancel_event is not None and parent_cancel_event.is_set()) or self.shared_stop.read()["stopped"]
            if killed:
                cancel_event.set()
                if kill_requested_at is None:
                    kill_requested_at = time.monotonic()
                elif time.monotonic() - kill_requested_at >= self.cancel_grace:
                    usage = ctx.usage_snapshot()
                    self.journal.checkpoint(subagent_id, usage["steps"], "parked on cancel_grace timeout", usage)
                    rec = self.journal.finish(
                        subagent_id,
                        status="parked",
                        reason="kill_grace_timeout: lease held until worker exits",
                        usage=usage,
                        receipt_summary={"cancelled": True, "lease_held": True},
                        lease_held=True,
                    )
                    return self._wrap_untrusted(subagent_id, spec["id"], "parked", rec["plain_reason"], None, usage, lease_held=True)

        usage = ctx.usage_snapshot()
        st = outcome_box.get("status")
        if st == "finished":
            receipt = outcome_box.get("receipt")
            receipt_summary = {
                "provider": receipt.get("provider") if isinstance(receipt, dict) else None,
                "receipt_hash": (receipt.get("receipt_hash") or receipt.get("result_hash")) if isinstance(receipt, dict) else None,
                "ok": receipt.get("ok", True) if isinstance(receipt, dict) else False,
                "dry_run": bool(receipt.get("dry_run", False)) if isinstance(receipt, dict) else False,
            }
            self.journal.finish(subagent_id, status="awaiting_verification", reason="completed_unverified", usage=usage, receipt_summary=receipt_summary, lease_held=False)
            return self._wrap_untrusted(subagent_id, spec["id"], "awaiting_verification", "output untrusted until verified", receipt, usage, lease_held=False)

        status = "parked" if st in ("cancelled", "budget_exhausted") else "failed"
        reason = outcome_box.get("error", st or "unknown_error")
        self.journal.finish(subagent_id, status=status, reason=reason, usage=usage, receipt_summary={"error": reason}, lease_held=False)
        return self._wrap_untrusted(subagent_id, spec["id"], status, reason, {"ok": False, "error": reason, "provider": expected_provider}, usage, lease_held=False)

    @staticmethod
    def _wrap_untrusted(subagent_id, spec_id, status, reason, receipt, usage, *, lease_held):
        return {
            "subagent_id": subagent_id,
            "spec_id": spec_id,
            "status": status,
            "plain_reason": reason,
            "receipt": copy.deepcopy(receipt),
            "usage": copy.deepcopy(usage),
            "lease_held": lease_held,
            "trusted": False,
            "trust": "untrusted_subagent",
            "data_only": True,
            "verified": False,
        }

    def verify_subagent_result(self, spec, result, *, expected_provider, allow_dry_run=False):
        """Parent explicitly verifies an untrusted sub-agent result from its receipt."""
        if result["status"] == "parked":
            return dict(result, verified=False, outcome="parked")
        ver = self.verifier.verify_step(
            {"verification": spec.get("verification") or {"method": "receipt_nonempty"}},
            result.get("receipt"),
            expected_provider=expected_provider,
            allow_dry_run=allow_dry_run,
        )
        out = copy.deepcopy(result)
        out["verification"] = ver
        out["outcome"] = ver["outcome"]
        out["verified"] = ver["verified"]
        if ver["verified"]:
            out["status"] = "completed"
        elif ver["outcome"] == "parked":
            out["status"] = "parked"
            out["plain_reason"] = ver["reason"]
        else:
            out["status"] = "failed"
            out["plain_reason"] = ver["reason"]
        return out

    def run_batch(
        self,
        parent_task_id,
        specs,
        runner_fn,
        *,
        parent_depth=0,
        parent_remaining_caps,
        live_policy_caps=None,
        parent_cancel_event=None,
        expected_provider="local",
        allow_dry_run=False,
    ):
        """Run a DAG of depth-1 sub-agents with frozen caps, budget accounting, and safe concurrency."""
        by_id = self._validate_specs(specs, parent_depth)
        remaining = normalize_caps(parent_remaining_caps)
        budget_lock = threading.Lock()
        results = {}
        pending = set(by_id)

        while pending:
            if (parent_cancel_event is not None and parent_cancel_event.is_set()) or self.shared_stop.read()["stopped"]:
                for sid in sorted(pending):
                    results[sid] = self._wrap_untrusted(
                        f"{parent_task_id}:{sid}:skipped", sid, "parked", "autonomy stopped", None,
                        {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0}, lease_held=False
                    )
                break

            ready = []
            blocked_by_failure = []
            for sid in sorted(pending):
                deps = by_id[sid]["depends_on"]
                if all(d in results for d in deps):
                    if all(results[d].get("verified") is True for d in deps):
                        ready.append(sid)
                    else:
                        blocked_by_failure.append(sid)

            for sid in blocked_by_failure:
                pending.remove(sid)
                results[sid] = self._wrap_untrusted(
                    f"{parent_task_id}:{sid}:blocked", sid, "parked", "dependency did not verify complete", None,
                    {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0}, lease_held=False
                )

            if not ready:
                break

            def launch(sid):
                spec = by_id[sid]
                with budget_lock:
                    frozen = compute_inherited_caps(remaining, spec["caps"], live_policy_caps)
                    if frozen["max_steps"] <= 0 or frozen["max_minutes"] <= 0 or frozen["max_tool_calls"] <= 0:
                        return sid, self._wrap_untrusted(
                            f"{parent_task_id}:{sid}:exhausted", sid, "parked", "parent_budget_exhausted", None,
                            {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0}, lease_held=False
                        )
                raw = self._run_one(
                    parent_task_id,
                    spec,
                    runner_fn,
                    frozen_caps=frozen,
                    expected_provider=expected_provider,
                    parent_cancel_event=parent_cancel_event,
                )
                verified = self.verify_subagent_result(
                    spec, raw, expected_provider=expected_provider, allow_dry_run=allow_dry_run
                )
                u = verified["usage"]
                with budget_lock:
                    remaining["max_steps"] = max(0, remaining["max_steps"] - int(u["steps"]))
                    remaining["max_minutes"] = round(max(0.0, remaining["max_minutes"] - float(u["minutes"])), 4)
                    remaining["max_tokens"] = max(0, remaining["max_tokens"] - int(u["tokens"]))
                    remaining["max_tool_calls"] = max(0, remaining["max_tool_calls"] - int(u["tool_calls"]))
                    remaining["max_sim_sats"] = max(0, remaining["max_sim_sats"] - int(u["sim_sats"]))
                return sid, verified

            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(ready))) as pool:
                for sid, res in pool.map(launch, ready):
                    pending.remove(sid)
                    results[sid] = res

        return {
            "results": results,
            "parent_remaining_caps": remaining,
            "active_leases": self.active_leases(),
        }
