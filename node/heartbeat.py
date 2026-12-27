"""Heartbeat: periodic health/state check, quiet unless material.

Every interval (default 30 min) the worker beats: pending approvals,
queued jobs, schedule due, ledger verify, disk free. The beat is
written to node-state/heartbeat.json and reflected in the machine
registry entry so the virtual terminal shows alive/stale honestly.
Only material changes surface (new pending approval, ledger failure,
disk low, going stale) — a healthy beat is silent.
"""

import json
import shutil
import time
from pathlib import Path

DEFAULT_INTERVAL = 1800
DISK_LOW_GB = 10


def beat(pending=0, queued=0, due=0, ledger_ok=None, disk_path=".",
         now=None, disk_free_gb=None, probes=None):
    now = int(time.time() if now is None else now)
    if disk_free_gb is not None:
        free_gb = disk_free_gb
    else:
        try:
            free_gb = round(shutil.disk_usage(disk_path).free / 1e9, 1)
        except OSError:
            free_gb = None
    attention = []
    if pending:
        attention.append(f"{pending} approval(s) pending")
    if due:
        attention.append(f"{due} schedule(s) due")
    if ledger_ok is False:
        attention.append("ledger verify FAILED")
    # ledger_ok=None means unverified/unknown — never reported healthy
    # (Astra #11), but also not a failure alarm by itself.
    if free_gb is not None and free_gb < DISK_LOW_GB:
        attention.append(f"disk low: {free_gb} GB free")
    # Deep health probes (Grok build round 4): material probe
    # states join attention; unknown stays recorded, not alarmed.
    probe_map = None
    if probes:
        probe_map = probes.get("probes", probes)
        attention.extend(probes.get("attention", []))
    return {
        "ts": now,
        "pending": pending,
        "queued": queued,
        "due": due,
        "ledger_ok": ledger_ok,
        "ledger_state": ("verified" if ledger_ok else
                         "failed" if ledger_ok is False else "unknown"),
        "disk_free_gb": free_gb,
        "probes": probe_map,
        "status": "attention" if attention else "ok",
        "attention": attention,
    }


def material_change(previous, current):
    """True when Jero/Mya should hear about this beat."""
    if previous is None:
        return current["status"] != "ok"
    if current["status"] != previous.get("status"):
        return True
    if set(current["attention"]) != set(previous.get("attention", [])):
        return True
    # Probe transitions into a material state surface even when the
    # attention wording happens to match (paired -> disconnected).
    from . import health_probes
    return bool(health_probes.probe_changes(
        previous.get("probes"), current.get("probes")))


def is_stale(record, now=None, interval=DEFAULT_INTERVAL):
    if not record:
        return True
    now = int(time.time() if now is None else now)
    return now - record["ts"] > 2 * interval


def age_label(record, now=None, interval=DEFAULT_INTERVAL):
    if not record:
        return "no heartbeat yet"
    now = int(time.time() if now is None else now)
    age = max(0, now - record["ts"])
    label = f"{age // 60}m ago" if age >= 60 else f"{age}s ago"
    return label + (" (STALE)" if is_stale(record, now, interval) else "")


class HeartbeatStore:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        if not self.path.exists():
            return None
        try:
            return json.loads(self.path.read_text("utf-8"))
        except (ValueError, OSError):
            return None

    def save(self, record):
        # Atomic tmp+replace (proof round): a kill mid-save must not
        # leave a partial heartbeat.json that load() reads as None
        # and the next beat treats as "no heartbeat yet".
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(record, indent=2, sort_keys=True)
                       + "\n", "utf-8")
        tmp.replace(self.path)
        return record
