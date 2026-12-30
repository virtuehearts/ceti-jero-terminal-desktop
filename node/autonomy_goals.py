"""Persistent long-horizon goals, wake-budget heartbeat, suggest-only actions & memory promotion.

All goal state is signed for integrity with the node identity. DesktopChannel is
required to activate, resume, pause, or approve memory promotions. Proactive
suggestions and memory promotions stay suggest-only until SysOp approves on desktop.
"""
import copy
import json
import secrets
import sqlite3
import time
from pathlib import Path

from .autonomy_planner import (
    DEFAULT_CAPS,
    _scan_unsafe,
    normalize_caps,
    validate_provider_selection,
)
from .autonomy_stop import SharedStop, cached_verify, require_desktop
from .general_autonomy import _digest

GOAL_STATES = frozenset({"suggested", "active", "paused", "parked", "completed", "failed"})
MAX_GOALS = 100
MAX_MEMORY_PROMOTIONS = 100
MAX_NOTIFICATIONS = 50

DEFAULT_WAKE_BUDGET = {
    "max_wakes_per_day": 6,
    "max_wakes_total": 30,
    "min_interval_seconds": 900,
}


def _message(state):
    return b"ceti/autonomy-goals/v1\x00" + json.dumps(state, sort_keys=True).encode()


def _normalize_wake_budget(raw=None):
    wb = dict(DEFAULT_WAKE_BUDGET)
    if raw is None:
        return wb
    if not isinstance(raw, dict):
        raise ValueError("wake_budget must be an object")
    for k, lo, hi in (
        ("max_wakes_per_day", 1, 96),
        ("max_wakes_total", 1, 1000),
        ("min_interval_seconds", 60, 86400 * 7),
    ):
        if k in raw and raw[k] is not None:
            v = raw[k]
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"invalid wake_budget.{k}")
            wb[k] = v
    return wb


def _empty_usage():
    return {"steps": 0, "minutes": 0.0, "tokens": 0, "tool_calls": 0, "sim_sats": 0, "wakes": 0}


def _compute_remaining(frozen_caps, usage, wake_budget):
    return {
        "max_steps": max(0, int(frozen_caps["max_steps"]) - int(usage["steps"])),
        "max_minutes": round(max(0.0, float(frozen_caps["max_minutes"]) - float(usage["minutes"])), 4),
        "max_tokens": max(0, int(frozen_caps["max_tokens"]) - int(usage["tokens"])),
        "max_tool_calls": max(0, int(frozen_caps["max_tool_calls"]) - int(usage["tool_calls"])),
        "max_sim_sats": max(0, int(frozen_caps["max_sim_sats"]) - int(usage["sim_sats"])),
        "wakes_total_remaining": max(0, int(wake_budget["max_wakes_total"]) - int(usage["wakes"])),
    }


class AutonomyGoalStore:
    """Signed SQLite store for long-horizon goals, heartbeats, and suggest-only promotions."""

    def __init__(self, root, identity, *, shared_stop=None):
        self.root = Path(root)
        self.directory = self.root / "node-state"
        self.path = self.directory / "autonomy-goals.sqlite3"
        self.lease_path = self.directory / "autonomy-goals-lease.sqlite3"
        self.identity = identity
        self.shared_stop = shared_stop or SharedStop(root, identity)

    def _load(self):
        if not self.path.exists():
            return {"goals": [], "memory_promotions": [], "notifications": []}
        db = sqlite3.connect(self.path, timeout=15)
        try:
            found = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='current'"
            ).fetchone()
            row = db.execute("SELECT body,sig FROM current WHERE id=1").fetchone() if found else None
        finally:
            db.close()
        if row is None:
            return {"goals": [], "memory_promotions": [], "notifications": []}
        state = json.loads(row[0])
        if not cached_verify(self.identity.public_key.hex(), _message(state), row[1]):
            raise ValueError("Invalid autonomy goals store or different identity")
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
        self.directory.mkdir(parents=True, exist_ok=True)
        lock_db = sqlite3.connect(self.lease_path, timeout=0)
        try:
            lock_db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            lock_db.close()
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                raise ValueError("autonomy goals store is busy") from exc
            raise
        try:
            state = self._load()
            result = fn(state)
            self._save(state)
            return result
        finally:
            try:
                lock_db.rollback()
            finally:
                lock_db.close()

    def _push_notification(self, state, *, kind, goal_id, message, now):
        note = {
            "id": secrets.token_hex(6),
            "ts": now,
            "kind": kind,
            "goal_id": goal_id,
            "message": str(message)[:240],
            "material": True,
        }
        state["notifications"].append(note)
        state["notifications"] = state["notifications"][-MAX_NOTIFICATIONS:]
        return note

    def list_goals(self, *, status=None):
        goals = self._load()["goals"]
        if status is not None:
            goals = [g for g in goals if g["status"] == status]
        return copy.deepcopy(goals)

    def get_goal(self, goal_id):
        for g in self._load()["goals"]:
            if g["goal_id"] == goal_id:
                return copy.deepcopy(g)
        return None

    def list_memory_promotions(self, *, status=None):
        items = self._load()["memory_promotions"]
        if status is not None:
            items = [m for m in items if m["status"] == status]
        return copy.deepcopy(items)

    def create_goal(
        self,
        title,
        goal,
        *,
        caps=None,
        policy=None,
        wake_budget=None,
        provider="local",
        model="local-default",
        allow_cloud=False,
        allowed_cloud_providers=(),
        next_wake_at=None,
        channel=None,
        now=None,
    ):
        """Create and activate a long-horizon goal. Requires local DesktopChannel."""
        require_desktop(channel)
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            raise ValueError("title must be 1..120 chars")
        if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1600:
            raise ValueError("goal must be 1..1600 chars")
        if _scan_unsafe({"title": title, "goal": goal}):
            raise ValueError("goal contains unsafe or secret-shaped content")
        prov, mod, locality = validate_provider_selection(
            provider, model, allow_cloud=allow_cloud, allowed_cloud_providers=allowed_cloud_providers
        )
        frozen_caps = normalize_caps(caps, policy=policy)
        wb = _normalize_wake_budget(wake_budget)
        ts = int(time.time() if now is None else now)
        wake_at = ts if next_wake_at is None else int(next_wake_at)
        usage = _empty_usage()

        record = {
            "goal_id": "goal_" + secrets.token_hex(6),
            "title": title.strip(),
            "goal": goal.strip(),
            "status": "active",
            "plain_reason": "enabled by SysOp on desktop",
            "provider": prov,
            "model": mod,
            "locality": locality,
            "allow_cloud": bool(allow_cloud and locality == "cloud"),
            "frozen_caps": frozen_caps,
            "wake_budget": wb,
            "budget_used": usage,
            "budget_remaining": _compute_remaining(frozen_caps, usage, wb),
            "wake_history": [],
            "next_wake_at": wake_at,
            "last_receipt": None,
            "last_checkpoint": None,
            "enabled_by_desktop": True,
            "origin": "desktop",
            "created_at": ts,
            "updated_at": ts,
        }

        def insert(state):
            if len(state["goals"]) >= MAX_GOALS:
                raise ValueError("autonomy goals store is full")
            state["goals"].append(record)
            return copy.deepcopy(record)

        return self._mutate(insert)

    def suggest_goal(self, title, goal, *, reason, estimated_caps=None, source_receipt=None, origin="mya", now=None):
        """Stage a proactive goal as suggest-only. Never executes until desktop enables."""
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            raise ValueError("title must be 1..120 chars")
        if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1600:
            raise ValueError("goal must be 1..1600 chars")
        if _scan_unsafe({"title": title, "goal": goal, "reason": reason}):
            raise ValueError("suggested goal contains unsafe or secret-shaped content")
        est_caps = normalize_caps(estimated_caps)
        wb = _normalize_wake_budget(None)
        ts = int(time.time() if now is None else now)
        usage = _empty_usage()

        record = {
            "goal_id": "sug_" + secrets.token_hex(6),
            "title": title.strip(),
            "goal": goal.strip(),
            "status": "suggested",
            "plain_reason": str(reason).strip()[:240] or "proactive suggestion",
            "provider": "local",
            "model": "local-default",
            "locality": "local",
            "allow_cloud": False,
            "frozen_caps": est_caps,
            "wake_budget": wb,
            "budget_used": usage,
            "budget_remaining": _compute_remaining(est_caps, usage, wb),
            "wake_history": [],
            "next_wake_at": None,
            "last_receipt": copy.deepcopy(source_receipt) if isinstance(source_receipt, dict) else None,
            "last_checkpoint": None,
            "enabled_by_desktop": False,
            "origin": str(origin)[:40],
            "created_at": ts,
            "updated_at": ts,
        }

        def insert(state):
            if len(state["goals"]) >= MAX_GOALS:
                raise ValueError("autonomy goals store is full")
            state["goals"].append(record)
            self._push_notification(
                state,
                kind="goal_suggested",
                goal_id=record["goal_id"],
                message=f"Suggested goal ready for review: {record['title']}",
                now=ts,
            )
            return copy.deepcopy(record)

        return self._mutate(insert)

    def enable_goal(
        self,
        goal_id,
        *,
        caps=None,
        policy=None,
        wake_budget=None,
        provider=None,
        model=None,
        allow_cloud=False,
        allowed_cloud_providers=(),
        next_wake_at=None,
        channel=None,
        now=None,
    ):
        """Enable a suggested goal or resume a paused/parked goal. DesktopChannel required."""
        require_desktop(channel)
        ts = int(time.time() if now is None else now)

        def change(state):
            for g in state["goals"]:
                if g["goal_id"] == goal_id:
                    if g["status"] not in ("suggested", "paused", "parked"):
                        raise ValueError(f"cannot enable goal in state {g['status']!r}")
                    prov = g["provider"] if provider is None else provider
                    mod = g["model"] if model is None else model
                    prov, mod, locality = validate_provider_selection(
                        prov, mod, allow_cloud=allow_cloud, allowed_cloud_providers=allowed_cloud_providers
                    )
                    # Cap edits apply when enabling newly queued / resumed work, never retroactively mid-run.
                    if caps is not None or policy is not None:
                        g["frozen_caps"] = normalize_caps(caps or g["frozen_caps"], policy=policy)
                    if wake_budget is not None:
                        g["wake_budget"] = _normalize_wake_budget(wake_budget)
                    g["provider"] = prov
                    g["model"] = mod
                    g["locality"] = locality
                    g["allow_cloud"] = bool(allow_cloud and locality == "cloud")
                    g["status"] = "active"
                    g["enabled_by_desktop"] = True
                    g["plain_reason"] = "enabled by SysOp on desktop"
                    g["next_wake_at"] = ts if next_wake_at is None else int(next_wake_at)
                    g["budget_remaining"] = _compute_remaining(g["frozen_caps"], g["budget_used"], g["wake_budget"])
                    g["updated_at"] = ts
                    return copy.deepcopy(g)
            raise ValueError(f"unknown goal {goal_id!r}")

        return self._mutate(change)

    def pause_goal(self, goal_id, *, reason="paused by SysOp", channel=None, now=None):
        """Pause an active goal. DesktopChannel required."""
        require_desktop(channel)
        ts = int(time.time() if now is None else now)

        def change(state):
            for g in state["goals"]:
                if g["goal_id"] == goal_id:
                    if g["status"] != "active":
                        raise ValueError("only active goals can be paused")
                    g["status"] = "paused"
                    g["plain_reason"] = str(reason)[:240]
                    g["updated_at"] = ts
                    return copy.deepcopy(g)
            raise ValueError(f"unknown goal {goal_id!r}")

        return self._mutate(change)

    def reserve_draft(self, goal_id, queue_key):
        """One signed reservation per draft chain, including across restarts."""
        def reserve(state):
            for goal in state["goals"]:
                if goal["goal_id"] == goal_id and goal["status"] == "active":
                    drafted = goal.setdefault("drafted", [])
                    if queue_key not in drafted:
                        drafted.append(queue_key)
                        return True
            return False
        return self._mutate(reserve)

    def record_receipt(
        self,
        goal_id,
        *,
        outcome,
        receipt_summary=None,
        usage=None,
        checkpoint=None,
        plain_reason="",
        next_wake_at=None,
        now=None,
    ):
        """Update goal budget, receipt, and state; notify on material transitions only."""
        if outcome not in ("in_progress", "completed", "failed", "parked"):
            raise ValueError(f"invalid receipt outcome {outcome!r}")
        ts = int(time.time() if now is None else now)

        def change(state):
            for g in state["goals"]:
                if g["goal_id"] != goal_id:
                    continue
                if isinstance(usage, dict):
                    g["budget_used"]["steps"] += int(usage.get("steps", 0))
                    g["budget_used"]["minutes"] = round(g["budget_used"]["minutes"] + float(usage.get("minutes", 0.0)), 4)
                    g["budget_used"]["tokens"] += int(usage.get("tokens", 0))
                    g["budget_used"]["tool_calls"] += int(usage.get("tool_calls", 0))
                    g["budget_used"]["sim_sats"] += int(usage.get("sim_sats", 0))
                g["budget_remaining"] = _compute_remaining(g["frozen_caps"], g["budget_used"], g["wake_budget"])
                if receipt_summary is not None:
                    g["last_receipt"] = copy.deepcopy(receipt_summary)
                if checkpoint is not None:
                    g["last_checkpoint"] = copy.deepcopy(checkpoint)
                g["updated_at"] = ts

                note = None
                if outcome == "in_progress":
                    rem = g["budget_remaining"]
                    if rem["max_steps"] <= 0 or rem["max_minutes"] <= 0 or rem["max_tool_calls"] <= 0:
                        g["status"] = "parked"
                        g["plain_reason"] = "goal_budget_exhausted"
                        g["next_wake_at"] = None
                        note = self._push_notification(
                            state, kind="goal_parked", goal_id=goal_id,
                            message=f"Goal paused (budget exhausted): {g['title']}", now=ts,
                        )
                    else:
                        g["plain_reason"] = plain_reason[:240] or "progress recorded"
                        if next_wake_at is not None:
                            g["next_wake_at"] = int(next_wake_at)
                else:
                    g["status"] = outcome
                    g["plain_reason"] = plain_reason[:240] or outcome
                    g["next_wake_at"] = None
                    note = self._push_notification(
                        state, kind=f"goal_{outcome}", goal_id=goal_id,
                        message=f"Goal {outcome}: {g['title']} ({g['plain_reason']})", now=ts,
                    )
                return {"goal": copy.deepcopy(g), "notification": note, "notify": note is not None}
            raise ValueError(f"unknown goal {goal_id!r}")

        return self._mutate(change)

    def heartbeat(self, *, now=None, dispatch_fn=None, max_wakes_per_tick=1):
        """Caller-ticked heartbeat respecting shared stop, wake budgets, and routine silence."""
        ts = int(time.time() if now is None else now)
        if self.shared_stop.read()["stopped"]:
            return {"woken": [], "notifications": [], "silent": True, "skipped": "autonomy stopped"}

        woken = []
        notifications = []
        to_dispatch = []

        def select_due(state):
            due = [
                g for g in state["goals"]
                if g["status"] == "active"
                and g.get("enabled_by_desktop") is True
                and g.get("next_wake_at") is not None
                and g["next_wake_at"] <= ts
            ]
            due.sort(key=lambda item: item["next_wake_at"])
            for g in due[: max(1, int(max_wakes_per_tick))]:
                wb = g["wake_budget"]
                day_cutoff = ts - 86400
                recent = [t for t in g["wake_history"] if t >= day_cutoff]
                g["wake_history"] = recent
                rem = _compute_remaining(g["frozen_caps"], g["budget_used"], wb)
                g["budget_remaining"] = rem

                if len(recent) >= wb["max_wakes_per_day"] or g["budget_used"]["wakes"] >= wb["max_wakes_total"]:
                    g["status"] = "parked"
                    g["plain_reason"] = "wake_budget_exhausted"
                    g["next_wake_at"] = None
                    g["updated_at"] = ts
                    note = self._push_notification(
                        state, kind="goal_parked", goal_id=g["goal_id"],
                        message=f"Goal parked (wake budget exhausted): {g['title']}", now=ts,
                    )
                    notifications.append(note)
                    continue

                if rem["max_steps"] <= 0 or rem["max_minutes"] <= 0 or rem["max_tool_calls"] <= 0:
                    g["status"] = "parked"
                    g["plain_reason"] = "goal_budget_exhausted"
                    g["next_wake_at"] = None
                    g["updated_at"] = ts
                    note = self._push_notification(
                        state, kind="goal_parked", goal_id=g["goal_id"],
                        message=f"Goal parked (budget exhausted): {g['title']}", now=ts,
                    )
                    notifications.append(note)
                    continue

                g["wake_history"].append(ts)
                g["budget_used"]["wakes"] += 1
                g["next_wake_at"] = ts + wb["min_interval_seconds"]
                g["budget_remaining"] = _compute_remaining(g["frozen_caps"], g["budget_used"], wb)
                g["updated_at"] = ts
                to_dispatch.append(copy.deepcopy(g))
                woken.append(g["goal_id"])

        self._mutate(select_due)

        if dispatch_fn is not None:
            for goal_snapshot in to_dispatch:
                if self.shared_stop.read()["stopped"]:
                    break
                res = dispatch_fn(goal_snapshot)
                if isinstance(res, dict) and res.get("outcome") in ("in_progress", "completed", "failed", "parked"):
                    updated = self.record_receipt(
                        goal_snapshot["goal_id"],
                        outcome=res["outcome"],
                        receipt_summary=res.get("receipt_summary"),
                        usage=res.get("usage"),
                        checkpoint=res.get("checkpoint"),
                        plain_reason=res.get("plain_reason", ""),
                        next_wake_at=res.get("next_wake_at"),
                        now=ts,
                    )
                    if updated["notification"] is not None:
                        notifications.append(updated["notification"])

        return {
            "woken": woken,
            "notifications": notifications,
            "silent": len(notifications) == 0,
            "skipped": None if (woken or notifications) else "nothing due",
        }

    def propose_memory_promotion(self, text, *, source, reason, receipt_hash=None, now=None):
        """Suggest-only memory promotion. Never writes directly to MEMORY.md."""
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 400:
            raise ValueError("promotion text must be 1..400 chars")
        if _scan_unsafe({"text": text, "reason": reason}):
            raise ValueError("memory promotion contains unsafe or secret-shaped content")
        ts = int(time.time() if now is None else now)
        item = {
            "promotion_id": "mem_" + secrets.token_hex(6),
            "text": text.strip(),
            "source": str(source)[:120],
            "reason": str(reason)[:200],
            "receipt_hash": str(receipt_hash)[:128] if receipt_hash else None,
            "status": "pending_review",
            "promoted": False,
            "content_hash": _digest({"text": text.strip(), "source": str(source)[:120]}),
            "created_at": ts,
            "reviewed_at": None,
        }

        def insert(state):
            if len(state["memory_promotions"]) >= MAX_MEMORY_PROMOTIONS:
                raise ValueError("memory promotion queue is full")
            state["memory_promotions"].append(item)
            self._push_notification(
                state, kind="memory_promotion_suggested", goal_id=None,
                message=f"Memory promotion awaiting desktop review ({item['promotion_id']})", now=ts,
            )
            return copy.deepcopy(item)

        return self._mutate(insert)

    def review_memory_promotion(self, promotion_id, *, approve, channel=None, now=None):
        """Desktop-only approval/rejection of a memory promotion suggestion."""
        require_desktop(channel)
        ts = int(time.time() if now is None else now)

        def change(state):
            for item in state["memory_promotions"]:
                if item["promotion_id"] == promotion_id:
                    if item["status"] != "pending_review":
                        raise ValueError("memory promotion already reviewed")
                    item["status"] = "approved_for_desktop_write" if approve else "rejected"
                    item["promoted"] = bool(approve)
                    item["reviewed_at"] = ts
                    return copy.deepcopy(item)
            raise ValueError(f"unknown memory promotion {promotion_id!r}")

        return self._mutate(change)

    def mya_suggests(self, *, queue_entries=None, parked_approvals=None, handler_health=None, limit=3):
        """Return up to `limit` real-state actions for the Home UI MYA SUGGESTS panel."""
        cap = max(1, min(int(limit), 3))
        state = self._load()
        suggestions = []

        for appr in (parked_approvals or []):
            suggestions.append({
                "id": f"appr:{appr.get('task_id', 'unknown')}:{appr.get('step_index', 0)}",
                "priority": 1,
                "kind": "review_approval",
                "label": f"Review parked approval ({appr.get('kind', 'step')})",
                "reason": str(appr.get("reason", "requires desktop approval"))[:140],
                "target_panel": "parked_approvals",
                "requires_desktop_confirm": True,
            })

        for g in state["goals"]:
            if g["status"] == "parked":
                suggestions.append({
                    "id": f"goal_parked:{g['goal_id']}",
                    "priority": 2,
                    "kind": "inspect_parked_goal",
                    "label": f"Inspect parked goal: {g['title'][:48]}",
                    "reason": g["plain_reason"][:140],
                    "target_panel": "goals",
                    "requires_desktop_confirm": True,
                })

        for entry in (queue_entries or []):
            if entry.get("state") in ("held", "invalid"):
                suggestions.append({
                    "id": f"queue:{entry.get('key', 'unknown')}",
                    "priority": 3,
                    "kind": "resolve_queue_entry",
                    "label": f"Resolve {entry['state']} queue item: {str(entry.get('key', ''))[:40]}",
                    "reason": str(entry.get("error", "needs desktop review"))[:140],
                    "target_panel": "queue",
                    "requires_desktop_confirm": True,
                })

        for mem in state["memory_promotions"]:
            if mem["status"] == "pending_review":
                suggestions.append({
                    "id": f"mem:{mem['promotion_id']}",
                    "priority": 4,
                    "kind": "review_memory_promotion",
                    "label": "Review memory promotion suggestion",
                    "reason": mem["text"][:140],
                    "target_panel": "memory_promotions",
                    "requires_desktop_confirm": True,
                })

        for g in state["goals"]:
            if g["status"] == "suggested":
                suggestions.append({
                    "id": f"goal_suggested:{g['goal_id']}",
                    "priority": 5,
                    "kind": "enable_suggested_goal",
                    "label": f"Enable suggested goal: {g['title'][:48]}",
                    "reason": g["plain_reason"][:140],
                    "target_panel": "goals",
                    "requires_desktop_confirm": True,
                })

        for name, info in sorted((handler_health or {}).items()):
            if isinstance(info, dict) and info.get("ok") is False:
                suggestions.append({
                    "id": f"handler:{name}",
                    "priority": 6,
                    "kind": "check_handler",
                    "label": f"Check offline handler: {name}",
                    "reason": str(info.get("reason", "handler unhealthy"))[:140],
                    "target_panel": "handler_health",
                    "requires_desktop_confirm": False,
                })

        suggestions.sort(key=lambda item: (item["priority"], item["id"]))
        return suggestions[:cap]
