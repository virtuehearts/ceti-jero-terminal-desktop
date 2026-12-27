"""Serialized per-workspace queue + interactive preempt (0.11.20).

One running job per workspace. A signed preempt request pauses a
render batch after the current image; the rest stay queued. VRAM
estimates that would spill past the headroom are refused plainly.
No model-side preempt decision: the flag must arrive signed.
"""
import threading

VRAM_TOTAL_MB = 6144
SPILL_HEADROOM_MB = 192


def vram_refusal(estimate_mb, total_mb=VRAM_TOTAL_MB):
    """Plain refusal string, or None when the estimate fits."""
    try:
        est = float(estimate_mb)
    except (TypeError, ValueError):
        return "VRAM estimate unreadable; refusing to guess"
    if est != est or est in (float("inf"), float("-inf")) or est < 0:
        return "VRAM estimate invalid; refusing"
    if est > total_mb - SPILL_HEADROOM_MB:
        return (f"VRAM estimate {est:.0f} MB exceeds "
                f"{total_mb - SPILL_HEADROOM_MB} MB usable "
                f"({total_mb} total, {SPILL_HEADROOM_MB} spill headroom)")
    return None


class WorkspaceQueue:
    def __init__(self):
        self._lock = threading.Lock()
        self._jobs = {}      # (workspace, job_id) -> dict
        self._order = []

    def enqueue(self, workspace, job_id, kind="job", *,
                preempt=False, signed=False, vram_mb=None):
        if preempt and not signed:
            raise ValueError("preempt must be on a signed job")
        if vram_mb is not None:
            refusal = vram_refusal(vram_mb)
            if refusal:
                return {"state": "refused", "reason": refusal}
        with self._lock:
            key = (str(workspace), str(job_id))
            if key in self._jobs:
                return {"state": self._jobs[key]["state"],
                        "duplicate": True}
            job = {"workspace": key[0], "job_id": key[1],
                   "kind": kind, "preempt": bool(preempt),
                   "state": "queued", "deferred": 0}
            self._jobs[key] = job
            self._order.append(key)
            return {"state": "queued"}

    def claim(self, workspace):
        """Claim next queued job iff none running in workspace."""
        with self._lock:
            ws = str(workspace)
            if any(j["state"] == "running" and j["workspace"] == ws
                   for j in self._jobs.values()):
                return None
            for key in self._order:
                job = self._jobs[key]
                if job["workspace"] == ws and job["state"] == "queued":
                    job["state"] = "running"
                    return dict(job)
            return None

    def complete(self, workspace, job_id):
        with self._lock:
            job = self._jobs.get((str(workspace), str(job_id)))
            if job is None:
                return {"state": "unknown"}
            job["state"] = "done"
            return {"state": "done"}

    def request_preempt(self, workspace, *, signed=False,
                        batch_remaining=0):
        """Signed interactive preempt: current image finishes, the
        remaining batch is deferred (re-queued), chat reloads via
        the swap orchestrator's normal cycle."""
        if not signed:
            raise ValueError("preempt must be signed; model text "
                             "cannot preempt")
        with self._lock:
            ws = str(workspace)
            running = [j for j in self._jobs.values()
                       if j["workspace"] == ws
                       and j["state"] == "running"]
            if not running:
                return {"preempted": False,
                        "reason": "nothing running in workspace"}
            job = running[0]
            job["preempt_after_current"] = True
            job["deferred"] = max(0, int(batch_remaining))
            return {"preempted": True, "job_id": job["job_id"],
                    "deferred": job["deferred"],
                    "chat_reload": True}

    def finish_current(self, workspace, job_id):
        """After current image: deferred tail returns to queued."""
        with self._lock:
            job = self._jobs.get((str(workspace), str(job_id)))
            if job is None:
                return {"state": "unknown"}
            if job.get("preempt_after_current"):
                job["state"] = "queued"
                job["preempt_after_current"] = False
                return {"state": "queued",
                        "deferred": job.get("deferred", 0)}
            job["state"] = "done"
            return {"state": "done", "deferred": 0}

    def status(self, workspace=None):
        with self._lock:
            jobs = [dict(j) for j in self._jobs.values()
                    if workspace is None
                    or j["workspace"] == str(workspace)]
            return {"jobs": jobs,
                    "running": sum(j["state"] == "running"
                                   for j in jobs),
                    "queued": sum(j["state"] == "queued"
                                  for j in jobs)}
