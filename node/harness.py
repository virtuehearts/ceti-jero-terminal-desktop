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

# Allowlisted tools: name -> job type + tier note. Handlers are the
# executor's allowlist interfaces; drive_sync/whatsapp_notify are
# interface stubs until paired on the laptop.
TOOLS = {
    "render": {"job_type": "render_batch", "tier": "auto<=32, mya<=128"},
    "kaggle": {"job_type": "kaggle_launch", "tier": "mya<=4 GPU-h"},
    "cloud_inference": {"job_type": "cloud_inference",
                        "tier": "free auto<=20k tok, mya<=200k"},
    "research": {"job_type": "research", "tier": "auto<=60min"},
    "schedule": {"job_type": "schedule", "tier": "mya"},
    "drive_sync": {"job_type": "custom", "tier": "mya, stub until paired"},
    "whatsapp_notify": {"job_type": "custom",
                        "tier": "mya, stub until paired"},
}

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


def run_once(root, identity, transport, ledger=None, goal=None,
             scheduler=None, dry_run=True, now=None):
    """One harness wake. Returns a report dict; executes nothing real
    in dry-run, and in live mode still only through the executor's
    approval gates (wired by the caller)."""
    root = Path(root)
    report = {"wake_files": load_wake_files(root), "dry_run": dry_run}
    proposals = transport.proposals()
    decisions = transport.decisions()
    decided = {d["envelope_hash"] for d in decisions}
    pending = sum(1 for p in proposals
                  if p["envelope_hash"] not in decided)
    due = scheduler.tick(now=now) if scheduler else []
    ledger_ok = True
    if ledger is not None:
        ledger_ok, _ = ledger.verify()
    record = hb.beat(pending=pending, queued=pending, due=len(due),
                     ledger_ok=ledger_ok, disk_path=str(root), now=now)
    store = hb.HeartbeatStore(root / "node-state" / "heartbeat.json")
    previous = store.load()
    store.save(record)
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
            transport.put_proposal(envelope)
            report["planned"].append({
                "step": spec["step"],
                "hash": envelope["envelope_hash"][:12] + "...",
                "type": envelope["job_type"],
            })
    report["tools"] = sorted(TOOLS)
    return report
