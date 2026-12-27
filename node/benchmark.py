"""Benchmark suite (0.10): fixed tasks, honest scoring.

Dry mode exercises proposal->policy->dispatch with fixture handlers
(no GPU/cloud). Live mode is Jero's laptop run. Results append to a
ledger file; no Hermes comparison claim exists until a baseline run
of the same suite is recorded — the report says so plainly.
"""
import json
import time
from pathlib import Path

TASKS = [
    {"id": "render-batch", "job_type": "render_batch",
     "payload": {"images": 4, "prompts_ref": "bench"},
     "cost": {"images": 4, "gpu_hours": 0.5}},
    {"id": "dev-branch", "job_type": "dev_task",
     "payload": {"task": "fix failing test on mya/bench branch"},
     "cost": {"minutes": 30}},
    {"id": "research-brief", "job_type": "research",
     "payload": {"topic": "local agent endurance", "minutes": 15},
     "cost": {"minutes": 15}},
    {"id": "schedule-queue", "job_type": "schedule",
     "payload": {"action": "create", "name": "bench-heartbeat"},
     "cost": {"minutes": 5}},
    {"id": "skill-create", "job_type": "custom",
     "payload": {"task": "create skill bench-skill disabled"},
     "cost": {"minutes": 10}},
]


def run_suite(dispatch, handlers=None, *, mode="dry", ledger=None):
    """handlers: job_type -> handler(env)->detail. Dry default
    fixture handlers succeed; live handlers injected by app."""
    if mode not in ("dry", "live"):
        raise ValueError("mode must be dry or live")
    handlers = handlers or {}
    results = []
    for task in TASKS:
        started = time.time()
        handler = handlers.get(task["job_type"],
                               lambda env, t=task: {"name": t["id"]})
        try:
            detail, envelope, result = dispatch.run(
                task["job_type"], dict(task["payload"]),
                dict(task["cost"]), handler)
            ok, note = True, result["status"]
        except Exception as exc:
            ok, note = False, str(exc)[:200]
        results.append({"id": task["id"], "passed": ok, "note": note,
                        "seconds": round(time.time() - started, 3)})
    passed = sum(1 for r in results if r["passed"])
    report = {"mode": mode, "passed": passed, "total": len(results),
              "results": results,
              "claim": ("dry fixture score — not a Hermes comparison; "
                        "baseline run required before any claim"
                        if mode == "dry" else
                        "live score — compare only against a recorded "
                        "baseline of this same suite")}
    if ledger is not None:
        ledger.append("benchmark", f"{mode}-{int(time.time())}",
                      {"passed": passed, "total": len(results),
                       "mode": mode})
    return report


def save_report(report, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as fh:
        fh.write(json.dumps({"at": int(time.time()), **report}) + "\n")
    return str(path)
