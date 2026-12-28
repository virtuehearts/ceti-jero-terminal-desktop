"""Long-task checkpoint + resume (Grok P0, 2026-12-28).

A multi-step signed sequence checkpoints after each successful step:
sequence hash (procedure pin) + completed step index + result hash,
atomically written and hash-chained to the previous checkpoint.
"Resume from step N" creates NEW signed proposals for the remainder
only. It approves nothing: every resumed step is classified by the
ordinary policy tiers, protected steps stay pending for Jero, and a
second resume of the same checkpoint is refused so a kill/restart
can never silently duplicate side effects. No silent continuation.
"""

import hashlib
import json
import os
import re
import time
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod
from . import procedures

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class LongTaskRefused(ValueError):
    pass


def _dir(root):
    return Path(root) / "node-state" / "long-tasks"


def _path(root, task_id):
    if not _ID_RE.match(task_id or ""):
        raise LongTaskRefused("task id must be a lowercase slug")
    return _dir(root) / f"{task_id}.json"


def _checkpoint_hash(record):
    core = {k: record[k] for k in (
        "task_id", "title", "steps", "sequence_sha256", "completed",
        "created_at", "prev_checkpoint_sha256")}
    canonical = json.dumps(core, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _save(root, record):
    record["checkpoint_sha256"] = _checkpoint_hash(record)
    path = _path(root, record["task_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   "utf-8")
    os.replace(tmp, path)
    return status(record)


def create(root, task_id, title, steps, *, now=None):
    steps = procedures.validate_steps(steps)
    if _path(root, task_id).exists():
        raise LongTaskRefused(f"long task {task_id!r} already exists")
    record = {
        "task_id": task_id, "title": str(title or task_id)[:160],
        "steps": steps,
        "sequence_sha256": procedures.sequence_hash(steps),
        "completed": [], "resumes": [],
        "created_at": int(time.time() if now is None else now),
        "prev_checkpoint_sha256": "",
    }
    return _save(root, record)


def load(root, task_id):
    path = _path(root, task_id)
    if not path.exists():
        return None
    try:
        record = json.loads(path.read_text("utf-8"))
        steps = procedures.validate_steps(record["steps"])
        ok = (procedures.sequence_hash(steps)
              == record["sequence_sha256"]
              and _checkpoint_hash(record)
              == record["checkpoint_sha256"]
              and [c["step"] for c in record["completed"]]
              == list(range(len(record["completed"]))))
    except Exception:
        ok = False
    if not ok:
        return {"task_id": task_id, "tampered": True,
                "error": "checkpoint hash mismatch — disabled, "
                         "owner review required"}
    record["tampered"] = False
    return record


def status(record):
    if record.get("tampered"):
        return {"task_id": record["task_id"], "tampered": True,
                "error": record["error"], "resumable": False}
    done = len(record["completed"])
    total = len(record["steps"])
    nxt = record["steps"][done] if done < total else None
    last = record["completed"][-1] if done else None
    resumed = any(r["checkpoint_sha256"]
                  == record["checkpoint_sha256"]
                  for r in record.get("resumes", []))
    return {
        "task_id": record["task_id"], "title": record["title"],
        "tampered": False, "completed_steps": done,
        "total_steps": total,
        "last_completed": ({"step": last["step"] + 1,
                            "job_type": record["steps"][last["step"]]
                            ["job_type"],
                            "result_hash": last["result_hash"][:16]}
                           if last else None),
        "next_step": ({"step": done + 1,
                       "job_type": nxt["job_type"]} if nxt else None),
        "state": "complete" if nxt is None else
                 "resume-proposed" if resumed else "checkpointed",
        "resumable": nxt is not None and not resumed,
        "checkpoint_sha256": record["checkpoint_sha256"][:16],
        "sequence_sha256": record["sequence_sha256"][:16],
        "note": "Resume creates new signed proposals only — "
                "nothing auto-runs; protected steps stay pending "
                "for Jero.",
    }


def list_tasks(root):
    base = _dir(root)
    if not base.exists():
        return []
    return [status(load(root, p.stem))
            for p in sorted(base.glob("*.json"))]


def record_success(root, task_id, step_index, result_hash, *,
                   ledger=None, now=None):
    """Checkpoint one successful step. Sequential only: a step can
    be recorded once, in order, with its signed result hash."""
    record = load(root, task_id)
    if record is None:
        raise LongTaskRefused(f"no long task {task_id!r}")
    if record.get("tampered"):
        raise LongTaskRefused(record["error"])
    if not _HASH_RE.match(result_hash or ""):
        raise LongTaskRefused("result_hash must be a sha256 hex digest")
    expected = len(record["completed"])
    if step_index != expected:
        raise LongTaskRefused(
            f"checkpoint is at step {expected + 1}; refusing to "
            f"record step {step_index + 1} out of order or twice")
    if expected >= len(record["steps"]):
        raise LongTaskRefused("long task already complete")
    record["prev_checkpoint_sha256"] = record["checkpoint_sha256"]
    record["completed"].append({
        "step": step_index, "result_hash": result_hash,
        "recorded_at": int(time.time() if now is None else now)})
    out = _save(root, record)
    if ledger is not None:
        ledger.append("long_task_checkpoint",
                      record["checkpoint_sha256"],
                      {"task_id": task_id, "step": step_index,
                       "result_hash": result_hash})
    return out


def resume(root, task_id, identity, transport, *, policy=None,
           ledger=None, now=None):
    """Re-propose only the remaining steps as fresh signed
    envelopes through policy tiers. Approves nothing."""
    record = load(root, task_id)
    if record is None:
        raise LongTaskRefused(f"no long task {task_id!r}")
    if record.get("tampered"):
        raise LongTaskRefused(record["error"])
    done = len(record["completed"])
    if done >= len(record["steps"]):
        raise LongTaskRefused("long task already complete")
    if any(r["checkpoint_sha256"] == record["checkpoint_sha256"]
           for r in record.get("resumes", [])):
        raise LongTaskRefused(
            "this checkpoint was already resumed — refusing a "
            "duplicate resume; record a step success or review "
            "the pending proposals")
    proposed = []
    for i in range(done, len(record["steps"])):
        step = record["steps"][i]
        payload = dict(step["payload"])
        payload.update({
            "long_task": task_id, "long_task_step": i,
            "long_task_sequence_sha256": record["sequence_sha256"],
            "long_task_checkpoint_sha256":
                record["checkpoint_sha256"],
            "resumed_after_step": done})
        envelope = envelope_mod.make_envelope(
            identity, step["job_type"], payload,
            cost=step["cost"], now=now)
        tier, reasons = policy_mod.classify(envelope, policy)
        transport.put_proposal(envelope)
        if ledger is not None:
            ledger.append("proposal", envelope["envelope_hash"],
                          {"job_type": step["job_type"],
                           "via": "long_task_resume",
                           "task_id": task_id, "step": i,
                           "tier": tier})
        proposed.append({
            "step": i + 1, "job_type": step["job_type"],
            "tier": tier, "reasons": reasons,
            "hash": envelope["envelope_hash"][:16],
            "pending_approval": tier != "auto",
            "protected": policy_mod.is_protected(envelope, tier)})
    record.setdefault("resumes", []).append({
        "checkpoint_sha256": record["checkpoint_sha256"],
        "from_step": done + 1,
        "proposal_hashes": [p["hash"] for p in proposed],
        "resumed_at": int(time.time() if now is None else now)})
    # Persist resume marker without changing checkpoint hash core.
    path = _path(root, task_id)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(
        {k: v for k, v in record.items() if k != "tampered"},
        indent=2, sort_keys=True) + "\n", "utf-8")
    os.replace(tmp, path)
    return {"task_id": task_id, "resumed_from_step": done + 1,
            "proposed": proposed,
            "note": "New signed proposals only — nothing auto-run; "
                    "protected steps pending for Jero."}
