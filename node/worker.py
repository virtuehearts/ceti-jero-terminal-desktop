"""QEMU worker agents: disposable guests that browse and do tasks.

Separate, deliberate profile from chamber.py's test bench (which has
NO networking). Worker guests default to no network adapter, no inbound ports, no host folder shares, no host credentials
inside the guest, a fresh disposable disk per task, and resource caps
enforced by QEMU flags (-smp, -m) plus a host watchdog for the time
budget. Unlimited time means no wall cap, but heartbeat + the
Jero/Mya kill switch always work, and a hard safety ceiling
(default 24h, Jero-changeable) forces re-approval.

A task needing sign-in, purchase, or publishing pauses and asks;
credentials never enter the guest by default. Those are Jero-only.

Honest status: envelope/policy/watchdog/trace/page are real and
tested. The guest image (Chromium + agent loop) and live browsing
proof are laptop checklist items; this box did not run a worker guest.
"""

import html
import json
import time
from pathlib import Path

from . import console

MODELS = ("heretic", "gemma-vision", "amd", "openrouter", "nvidia")
SAFETY_CEILING_MINUTES = 24 * 60  # re-approval after this, even unlimited
TRACE_SCHEMA = "ceti-worker-trace/1"


def validate_budget(payload):
    """Return list of problems with a qemu_worker payload (empty = ok)."""
    problems = []
    if not (payload.get("task") or "").strip():
        problems.append("task description required")
    vcpus = payload.get("vcpus", 1)
    if not isinstance(vcpus, int) or vcpus < 1:
        problems.append("vcpus must be a positive integer")
    ram = payload.get("ram_mb", 2048)
    if not isinstance(ram, int) or ram < 512:
        problems.append("ram_mb must be at least 512")
    minutes = payload.get("time_budget_minutes")
    if minutes is not None and (not isinstance(minutes, (int, float))
                                or minutes <= 0):
        problems.append("time_budget_minutes must be positive or null "
                        "(unlimited)")
    model = payload.get("model", "heretic")
    if model not in MODELS:
        problems.append(f"model must be one of {MODELS} (explicit, "
                        "no silent switch)")
    return problems


def qemu_flags(payload, disk_path):
    """Resource + isolation flags for the worker guest."""
    for key, default, minimum in (("vcpus", 1, 1), ("ram_mb", 2048, 512)):
        value = payload.get(key, default)
        if type(value) is not int or value < minimum:
            raise ValueError(f"{key} must be an integer >= {minimum}")
    return [
        "-smp", str(payload.get("vcpus", 1)),
        "-m", str(payload.get("ram_mb", 2048)),
        "-nic", "none",
        # Fresh disposable disk per task; no host shares, ever.
        "-snapshot",
        "-drive", f"file={disk_path},format=qcow2,if=virtio",
        "-display", "none",
    ]


def watchdog(started_at, payload, now=None, killed=False):
    """Host watchdog decision: run / kill-time / kill-ceiling / killed."""
    if killed:
        return {"action": "kill", "reason": "kill switch (signed decision)"}
    now = int(time.time() if now is None else now)
    elapsed_min = (now - started_at) / 60
    budget = payload.get("time_budget_minutes")
    if budget is not None and elapsed_min >= budget:
        return {"action": "kill",
                "reason": f"time budget {budget} min reached"}
    if elapsed_min >= SAFETY_CEILING_MINUTES:
        return {"action": "kill",
                "reason": "24h safety ceiling: re-approval required"}
    return {"action": "run", "elapsed_minutes": round(elapsed_min, 1),
            "budget_minutes": budget}


def write_trace(directory, worker_id, payload, steps, outcome,
                envelope_hash="", now=None):
    """Trace + JSON sidecar record, gallery-style."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    trace = {
        "schema": TRACE_SCHEMA,
        "worker_id": worker_id,
        "task": payload.get("task", ""),
        "model": payload.get("model", "heretic"),
        "budget": {"vcpus": payload.get("vcpus", 1),
                   "ram_mb": payload.get("ram_mb", 2048),
                   "time_budget_minutes": payload.get("time_budget_minutes")},
        "browsing": bool(payload.get("browsing")),
        "domains": payload.get("domains", []),
        "steps": steps,
        "outcome": outcome,
        "envelope_hash": envelope_hash,
        "created_at": int(time.time() if now is None else now),
    }
    path = directory / f"{worker_id}.json"
    path.write_text(json.dumps(trace, indent=2, sort_keys=True) + "\n",
                    "utf-8")
    return path


def _esc(v):
    return html.escape(str(v), quote=True)


def render_workers_page(workers, fixture=False):
    """Workers list + launch form (fixture data labelled)."""
    rows = "".join(
        f"<tr><td>{_esc(w['id'])}</td><td>{_esc(w['task'])}</td>"
        f"<td>{_esc(w['state'])}</td><td>{_esc(w['vcpus'])} vCPU / "
        f"{_esc(w['ram_mb'])} MB</td>"
        f"<td>{_esc(w['elapsed'])} / {_esc(w['budget'])}</td>"
        f"<td>{_esc(w['model'])}</td></tr>" for w in workers)
    label = "FIXTURE workers — demo data" if fixture else "live workers"
    body = f"""
<div class="panel"><h2>QEMU WORKERS // {label.upper()}</h2>
<table><tr><th>id</th><th>task</th><th>state</th><th>resources</th>
<th>elapsed / budget</th><th>model</th></tr>
{rows or '<tr><td colspan="6" class="dim">no workers running</td></tr>'}
</table>
<h2>LAUNCH WORKER</h2>
<p>Task <input class="filter" placeholder="browse and summarise..."></p>
<p>vCPUs <select><option>1</option><option>2</option></select>
RAM <select><option>2048 MB</option><option>4096 MB</option></select>
Time <select><option>30 min</option><option>2 h</option>
<option>unlimited (Jero-only, 24h ceiling)</option></select>
Model <select><option>Heretic (local)</option>
<option>Gemma vision (local)</option><option>NVIDIA free</option>
<option>OpenRouter free</option><option>AMD</option></select></p>
<p class="dim">Launching proposes a signed qemu_worker envelope.
Bounded browsing within caps is Mya-approve; unlimited time, over
2 vCPU, high RAM, or any login/purchase/publish is Jero-only.
Credentials never enter the guest. Kill is a signed decision;
console commands never execute jobs.</p></div>
"""
    state = {"node_id": "workers", "display_name": "QEMU workers",
             "role": "guests", "queued": len(workers)}
    return console.page("QEMU workers — node console",
                        "WORKERS // TERMINAL READY", state, body_html=body)
