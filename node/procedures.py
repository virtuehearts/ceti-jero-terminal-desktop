"""Human-promoted procedures (Grok build round 4, assignment 1).

After a successful multi-step run, the owner may save the verified
tool/job sequence as a pinned, editable procedure. This is the
smallest autonomy win that fits the trust model:

- Promotion is human only. Nothing auto-promotes; a model cannot
  "remember this workflow" past the ledger.
- Saving is tiered like the work itself: a sequence containing a
  protected (Jero-tier) step needs a Jero-role promotion; otherwise
  Mya-role is enough. The role is checked here, outside the model.
- The stored sequence is hash-pinned (sha256 of the canonical
  steps). Any edit that does not go through re-approval leaves the
  hash stale: the procedure loads disabled + tampered and can never
  be proposed until the owner re-approves the exact new bytes.
- A procedure is only a template. Proposing one creates ordinary
  signed envelopes, classified by policy tiers like any other job.
  It signs no approval and bypasses nothing.
"""

import hashlib
import json
import re
import time
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod

MAX_STEPS = 16
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_ROLE_RANK = {"auto": 0, "mya": 1, "jero": 2}


class ProcedureRefused(ValueError):
    """Plain refusal: tampered, under-approved, or malformed."""


def _dir(root, name):
    return Path(root) / "skills" / "procedures" / name


def _path(root, name):
    return _dir(root, name) / "PROCEDURE.json"


def sequence_hash(steps):
    canonical = json.dumps(steps, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_steps(steps):
    """Normalize + validate a step sequence. Each step is a signed
    job spec: {job_type, payload, cost?}. Secret-shaped payload
    keys are refused by the envelope guard. Returns clean steps."""
    if not isinstance(steps, list) or not steps:
        raise ProcedureRefused("procedure needs at least one step")
    if len(steps) > MAX_STEPS:
        raise ProcedureRefused(
            f"procedure capped at {MAX_STEPS} steps")
    clean = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ProcedureRefused(f"step {i} is not an object")
        job_type = step.get("job_type") or step.get("tool")
        if not isinstance(job_type, str) or not job_type.strip():
            raise ProcedureRefused(f"step {i} has no job_type")
        payload = step.get("payload", step.get("args", {}))
        cost = step.get("cost") or {}
        if not isinstance(payload, dict) or not isinstance(cost, dict):
            raise ProcedureRefused(
                f"step {i} payload/cost must be objects")
        # Same secret guard envelopes use; raises ValueError.
        envelope_mod._reject_secret_shaped(payload, f"step{i}.payload")
        clean.append({"job_type": job_type.strip(),
                      "payload": payload, "cost": cost})
    return clean


def required_role(steps, policy=None):
    """Highest tier across the sequence, from policy classification
    of each step as if it were proposed today."""
    role = "mya"  # saving itself is at least a Mya-tier act
    for step in steps:
        tier, _ = policy_mod.classify(
            {"job_type": step["job_type"], "payload": step["payload"],
             "cost": step["cost"]}, policy)
        if _ROLE_RANK[tier] > _ROLE_RANK[role]:
            role = tier
        if policy_mod.is_protected(
                {"job_type": step["job_type"],
                 "payload": step["payload"]}, tier):
            role = "jero"
    return role


def _check_role(steps, approver_role, policy=None):
    need = required_role(steps, policy)
    if _ROLE_RANK.get(approver_role, -1) < _ROLE_RANK[need]:
        raise ProcedureRefused(
            f"this sequence needs {need}-role promotion; "
            f"{approver_role!r} cannot promote it")
    return need


def save_procedure(root, name, steps, *, approver_role,
                   source_job_hashes=(), policy=None, now=None):
    """Owner promotes a verified sequence. Returns the record."""
    if not _NAME_RE.match(name or ""):
        raise ProcedureRefused(
            "procedure name must be a lowercase slug")
    steps = validate_steps(steps)
    need = _check_role(steps, approver_role, policy)
    record = {
        "name": name,
        "steps": steps,
        "sequence_sha256": sequence_hash(steps),
        "source_job_hashes": [str(h) for h in source_job_hashes],
        "required_role": need,
        "approved_by_role": approver_role,
        "approved_at": int(time.time() if now is None else now),
        "enabled": True,
    }
    path = _path(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   "utf-8")
    tmp.replace(path)
    return record


def load_procedure(root, name):
    """Load + hash-check. Tampered/disabled state is reported,
    never hidden; a missing procedure returns None."""
    path = _path(root, name)
    if not path.exists():
        return None
    try:
        record = json.loads(path.read_text("utf-8"))
    except (ValueError, OSError):
        return {"name": name, "enabled": False, "tampered": True,
                "error": "PROCEDURE.json unreadable; disabled"}
    steps = record.get("steps")
    try:
        clean = validate_steps(steps)
        digest = sequence_hash(clean)
    except (ProcedureRefused, ValueError):
        clean, digest = steps, None
    tampered = digest != record.get("sequence_sha256")
    record["tampered"] = tampered
    record["enabled"] = bool(record.get("enabled")) and not tampered
    if tampered:
        record["error"] = ("sequence hash mismatch — edited after "
                           "approval; disabled until re-approved")
    return record


def list_procedures(root):
    base = Path(root) / "skills" / "procedures"
    if not base.exists():
        return []
    return [load_procedure(root, d.name)
            for d in sorted(base.iterdir())
            if d.is_dir() and (d / "PROCEDURE.json").exists()]


def edit_procedure(root, name, steps):
    """Owner edit: new steps land disabled. The approved hash stays
    pinned to the old sequence, so the edit is tamper-evident until
    reapprove_procedure() pins the new bytes."""
    record = load_procedure(root, name)
    if record is None:
        raise ProcedureRefused(f"no procedure {name!r}")
    steps = validate_steps(steps)
    record["steps"] = steps
    record["enabled"] = False
    record.pop("tampered", None)
    record.pop("error", None)
    path = _path(root, name)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   "utf-8")
    tmp.replace(path)
    return load_procedure(root, name)


def reapprove_procedure(root, name, *, approver_role, policy=None,
                        now=None):
    """Re-pin the current (edited) sequence after owner review."""
    path = _path(root, name)
    if not path.exists():
        raise ProcedureRefused(f"no procedure {name!r}")
    record = json.loads(path.read_text("utf-8"))
    steps = validate_steps(record.get("steps"))
    need = _check_role(steps, approver_role, policy)
    record.update({
        "steps": steps,
        "sequence_sha256": sequence_hash(steps),
        "required_role": need,
        "approved_by_role": approver_role,
        "approved_at": int(time.time() if now is None else now),
        "enabled": True,
    })
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                   "utf-8")
    tmp.replace(path)
    return load_procedure(root, name)


def propose_procedure(root, name, identity, transport, policy=None,
                      ledger=None, now=None, dry_run=False):
    """Propose every step as an ordinary signed envelope through
    policy tiers. Approves nothing; protected steps stay pending
    for Jero exactly like hand-queued work."""
    record = load_procedure(root, name)
    if record is None:
        raise ProcedureRefused(f"no procedure {name!r}")
    if record.get("tampered") or not record.get("enabled"):
        raise ProcedureRefused(
            record.get("error") or "procedure is disabled")
    proposed = []
    for i, step in enumerate(record["steps"]):
        payload = dict(step["payload"])
        payload.setdefault("procedure", name)
        payload.setdefault("procedure_step", i)
        payload.setdefault("procedure_sha256",
                           record["sequence_sha256"])
        envelope = envelope_mod.make_envelope(
            identity, step["job_type"], payload,
            cost=step["cost"], now=now)
        tier, reasons = policy_mod.classify(envelope, policy)
        if not dry_run:
            transport.put_proposal(envelope)
            if ledger is not None:
                ledger.append(
                    "proposal", envelope["envelope_hash"],
                    {"job_type": step["job_type"], "via": "procedure",
                     "procedure": name, "step": i, "tier": tier})
        proposed.append({
            "step": i, "job_type": step["job_type"], "tier": tier,
            "reasons": reasons,
            "hash": envelope["envelope_hash"][:16],
            "pending_approval": tier != "auto",
        })
    return {"procedure": name, "dry_run": dry_run,
            "proposed": proposed}
