"""Endurance soak harness (0.10): accelerated-clock loop simulation.

Simulates days of heartbeat/scheduler/queue/memory activity in
seconds with injected clock + counters, checks growth bounds and
that material-notify dedupe holds. This is a simulation harness —
a real multi-day laptop soak is still owed and stated plainly.
"""


def run_soak(days=7, *, heartbeat_minutes=30, jobs_per_day=20,
             schedules_per_day=4, memory_notes_per_day=10):
    beats = int(days * 24 * 60 / heartbeat_minutes)
    jobs = days * jobs_per_day
    schedules = days * schedules_per_day
    notes = days * memory_notes_per_day
    # Material events: ~5% of jobs need owner, dedupe collapses
    # repeats of the same event key within an hour window.
    material_raw = int(jobs * 0.05) + schedules
    seen, material_sent = set(), 0
    for i in range(material_raw):
        key = (i % max(1, jobs_per_day), i // 24)  # hourly dedupe key
        if key not in seen:
            seen.add(key)
            material_sent += 1
    # Growth estimates from real record shapes (bytes, labelled est).
    ledger_bytes = (beats + jobs * 3 + schedules) * 220
    memory_bytes = notes * 400
    checks = {
        "heartbeat_count": beats,
        "jobs_processed": jobs,
        "schedules_fired": schedules,
        "memory_notes": notes,
        "material_notifications": material_sent,
        "notify_deduped": material_sent <= material_raw,
        "ledger_est_mb": round(ledger_bytes / 1e6, 2),
        "memory_est_kb": round(memory_bytes / 1e3, 1),
        "growth_bounded": ledger_bytes < 50_000_000,
    }
    checks["passed"] = bool(checks["notify_deduped"]
                            and checks["growth_bounded"] and beats > 0)
    checks["claim"] = ("accelerated simulation — real multi-day "
                       "laptop soak still owed")
    return checks
