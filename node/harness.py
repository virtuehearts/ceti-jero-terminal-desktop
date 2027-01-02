"""Harness loop skeleton — Muse/OpenClaw-like experience, honestly
a skeleton. Wake -> load AGENT.md/MEMORY.md/HEARTBEAT.md -> heartbeat
checklist -> plan -> propose signed jobs -> execute approved work via
the tool registry -> observe/report -> memory note.

Every consequential step is approval-gated by the node layer exactly
as before: the harness proposes, tiers decide who approves, the
executor refuses anything unsigned/expired/replayed/wrong-tier. The
loop is dry-run capable and claims no autonomy beyond that.
"""

import hashlib
from pathlib import Path

from . import heartbeat as hb
from . import envelope as envelope_mod
from . import planner
from . import policy as policy_mod

# Allowlisted tools: name -> job type + tier note. Handlers are the
# executor's allowlist interfaces; drive_sync/whatsapp_notify are
# interface stubs until paired on the laptop.
from . import tools as _tools_mod
TOOLS = {name: {"tier": spec["tier"], "scope": spec["scope"]}
         for name, spec in _tools_mod.TOOLS.items()}
TOOLS.update({
    "drive_sync": {"job_type": "custom", "tier": "mya, stub until paired"},
    "whatsapp_notify": {"job_type": "custom",
                        "tier": "mya, stub until paired"},
})

WAKE_FILES = ("AGENT.md", "MEMORY.md", "HEARTBEAT.md")


def load_wake_files(root):
    """Read the standing files the harness loads every wake."""
    root = Path(root)
    loaded = {}
    for name in WAKE_FILES:
        path = root / name
        if path.exists():
            text = path.read_text("utf-8")
            loaded[name] = {
                "bytes": len(text.encode("utf-8")),
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
        else:
            loaded[name] = None
    return loaded


def job_counts(proposals, decisions, results, node_id, now=None, desktop_queued=0):
    """Use the same signed local receipts and tier decisions on both surfaces."""
    from . import identity
    policy = policy_mod.load_policy(Path(__file__).with_name("policy.json"))
    terminal = {}
    for row in results:
        try:
            if (not isinstance(row, dict) or row.get("schema") != envelope_mod.RESULT_SCHEMA
                    or row.get("status") not in ("done", "failed", "rejected")
                    or row.get("detail", {}).get("dry_run") or row.get("executor") != node_id):
                continue
            pub = row["executor_public_key"]
            body = envelope_mod._unsigned(row)
            digest = envelope_mod.sha256_hex({k: v for k, v in body.items() if k != "result_hash"})
            if (identity.node_id_for_public_key(bytes.fromhex(pub)) == node_id
                    and digest == row["result_hash"]
                    and identity.verify(pub, envelope_mod.canonical(body), row["signature"])):
                terminal[row["envelope_hash"]] = row["status"]
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    counts = dict(pending=0, queued=desktop_queued,
                  completed=sum(status == "done" for status in terminal.values()))
    seen = set()
    for job in proposals:
        if not envelope_mod.verify_envelope(job, now=now)[0]:
            continue
        ref = job["envelope_hash"]
        if ref in seen:
            continue
        seen.add(ref)
        if ref in terminal:
            continue
        tier, _ = policy_mod.classify(job, policy)
        valid = [d for d in decisions if isinstance(d, dict) and d.get("envelope_hash") == ref
                 and envelope_mod.verify_decision(d, job, now=now)[0]]
        if any(policy_mod.denial_satisfies(d, policy) for d in valid):
            continue
        approved = tier == "auto" or any(policy_mod.decision_satisfies(d, tier, policy)
                                          for d in valid)
        counts["queued" if approved else "pending"] += 1
    return counts


def run_once(root, identity, transport, ledger=None, goal=None,
             scheduler=None, dry_run=True, now=None, desktop_queued=0):
    """One harness wake. Returns a report dict; executes nothing real
    in dry-run, and in live mode still only through the executor's
    approval gates (wired by the caller)."""
    root = Path(root)
    report = {"wake_files": load_wake_files(root), "dry_run": dry_run}
    counts = job_counts(transport.proposals(), transport.decisions(), transport.results(),
                        identity.node_id, now, desktop_queued)
    pending, queued = counts["pending"], counts["queued"]
    due = []
    if scheduler:
        from .autonomy_stop import SharedStop
        try:
            stopped = SharedStop(root, identity).read()["stopped"]
        except ValueError:
            stopped = True
        if not stopped:
            due = scheduler.tick(now=now, dry_run=dry_run)
    ledger_ok = None  # unknown until a ledger is supplied+verified
    if ledger is not None:
        ledger_ok, _ = ledger.verify()
    record = hb.beat(pending=pending, queued=queued, due=len(due),
                     ledger_ok=ledger_ok, disk_path=str(root), now=now)
    record["completed"] = counts["completed"]
    store = hb.HeartbeatStore(root / "node-state" / "heartbeat.json")
    previous = store.load()
    if not dry_run:
        store.save(record)  # preview mutates nothing (Astra #4)
    report["heartbeat"] = record
    report["surface"] = hb.material_change(previous, record)
    report["due_schedules"] = due
    report["planned"] = []
    if goal:
        hashes = {}
        for spec in planner.plan(goal):
            envelope = envelope_mod.make_envelope(
                identity, spec["job_type"], spec["payload"],
                cost=spec["cost"], now=now,
                depends_on=[hashes[step] for step in spec["depends_on"]])
            hashes[spec["step"]] = envelope["envelope_hash"]
            if not dry_run:
                transport.put_proposal(envelope)
            report["planned"].append({
                "step": spec["step"],
                "hash": envelope["envelope_hash"][:12] + "...",
                "type": envelope["job_type"],
            })
    report["tools"] = sorted(TOOLS)
    return report
