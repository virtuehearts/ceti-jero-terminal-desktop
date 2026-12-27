"""Deep health probes (Grok build round 4, assignment 4).

Process-alive is not healthy. These probes report honest states
for the four silent-failure seams of a 24/7 Windows laptop —
CUDA context loss (driver TDR / Modern Standby), tunnel
half-open sockets, WhatsApp session drift, and sleep/resume
gaps. Unreadable is "unknown", never invented healthy. Fixture
inputs drive the tests; no live hardware is required.
"""

import shutil
import subprocess
import time
from pathlib import Path

# States that should surface in a heartbeat attention line.
MATERIAL = {
    "cuda": ("absent",),
    "tunnel": ("half-open", "down"),
    "whatsapp": ("disconnected",),
    "sleep": ("gap-detected",),
}


def cuda_probe(*, smi_text=None, runner=None, which=shutil.which):
    """present / absent / unknown.

    nvidia-smi answering with a GPU row = present; answering
    "No devices were found" = absent; binary missing or output
    unreadable = unknown (never guessed)."""
    if smi_text is None:
        exe = which("nvidia-smi")
        if not exe:
            return {"state": "unknown",
                    "detail": "nvidia-smi not found"}
        try:
            run = runner or (lambda: subprocess.run(
                [exe, "--query-gpu=name,memory.used,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10))
            out = run()
            smi_text = (getattr(out, "stdout", "") or "") + \
                (getattr(out, "stderr", "") or "")
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"state": "unknown",
                    "detail": f"nvidia-smi unreadable: {exc}"}
    text = (smi_text or "").strip()
    if not text:
        return {"state": "unknown", "detail": "nvidia-smi silent"}
    if "no devices" in text.lower() or "no gpu" in text.lower():
        return {"state": "absent", "detail": text.splitlines()[0][:120]}
    first = text.splitlines()[0]
    parts = [p.strip() for p in first.split(",")]
    if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
        return {"state": "present", "gpu": parts[0],
                "vram_used_mb": int(parts[1]),
                "vram_total_mb": int(parts[2])}
    return {"state": "unknown",
            "detail": f"unparsed nvidia-smi output: {first[:120]}"}


def tunnel_probe(*, listener_up=None, last_handshake_at=None,
                 now=None, stale_after_s=300):
    """up / half-open / down / unknown.

    Half-open is the silent killer: local listener bound, but no
    successful handshake/traffic recently — the far end is gone
    and nothing has thrown yet."""
    now = time.time() if now is None else now
    if listener_up is None:
        return {"state": "unknown", "detail": "listener not probed"}
    if not listener_up:
        return {"state": "down", "detail": "no local listener"}
    if last_handshake_at is None:
        return {"state": "unknown",
                "detail": "listener up, handshake never recorded"}
    age = max(0.0, now - float(last_handshake_at))
    if age > stale_after_s:
        return {"state": "half-open",
                "detail": f"listener up, last handshake {int(age)}s ago",
                "handshake_age_s": int(age)}
    return {"state": "up", "handshake_age_s": int(age)}


def whatsapp_probe(state=None, *, state_path=None):
    """paired / awaiting-scan / disconnected / unknown.

    Reads the bridge display state (node-state/whatsapp.json).
    A live QR means awaiting-scan — never reported paired."""
    if state is None and state_path is not None:
        path = Path(state_path)
        if not path.exists():
            return {"state": "unknown",
                    "detail": "no bridge state file"}
        try:
            import json
            state = json.loads(path.read_text("utf-8"))
        except (ValueError, OSError):
            return {"state": "unknown",
                    "detail": "bridge state unreadable"}
    if not isinstance(state, dict):
        return {"state": "unknown", "detail": "bridge state not probed"}
    raw = str(state.get("state") or "").lower()
    if raw == "paired":
        return {"state": "paired",
                "paired_masked": state.get("paired_masked", "")}
    if raw in ("awaiting_scan", "awaiting-scan", "qr"):
        return {"state": "awaiting-scan",
                "detail": "QR live; not paired until scanned"}
    if raw in ("disconnected", "not_paired", "not-paired", "closed"):
        return {"state": "disconnected", "detail": raw}
    return {"state": "unknown", "detail": f"bridge state {raw!r}"}


def sleep_probe(*, last_beat_ts=None, now=None, interval=1800):
    """clean / gap-detected / unknown. A beat gap beyond twice
    the interval means the laptop slept, stalled, or was off —
    recorded, not hidden."""
    if last_beat_ts is None:
        return {"state": "unknown", "detail": "no previous heartbeat"}
    now = time.time() if now is None else now
    gap = int(now - float(last_beat_ts))
    if gap > 2 * interval:
        return {"state": "gap-detected", "gap_s": gap}
    return {"state": "clean", "gap_s": max(0, gap)}


def deep_health(*, cuda=None, tunnel=None, whatsapp=None, sleep=None):
    """Aggregate probe dicts (each already probed) with the
    material-attention lines a heartbeat should surface."""
    probes = {
        "cuda": cuda or {"state": "unknown", "detail": "not probed"},
        "tunnel": tunnel or {"state": "unknown",
                             "detail": "not probed"},
        "whatsapp": whatsapp or {"state": "unknown",
                                 "detail": "not probed"},
        "sleep": sleep or {"state": "unknown",
                           "detail": "not probed"},
    }
    attention = []
    for name, probe in probes.items():
        if probe.get("state") in MATERIAL[name]:
            detail = probe.get("detail") or probe.get("state")
            attention.append(f"{name}: {probe['state']} ({detail})")
    return {"probes": probes, "attention": attention}


def probe_changes(previous, current):
    """Material state transitions between two probe aggregates."""
    if not previous or not current:
        return []
    changes = []
    for name in MATERIAL:
        before = (previous.get(name) or {}).get("state")
        after = (current.get(name) or {}).get("state")
        if before != after and after in MATERIAL[name]:
            changes.append(f"{name} {before} -> {after}")
    return changes
