"""Signed scratch queue with synthetic fetches, including two process exits."""
import os
import multiprocessing
import threading
from pathlib import Path
import tempfile
import time

if __package__:
    from .proof_common import Refused, run
    from .proof_live_quality import scratch
    from .proof_tts_residency import rss
else:
    from proof_common import Refused, run
    from proof_live_quality import scratch
    from proof_tts_residency import rss

from node.scheduler import make_schedule

LIMIT = 65536


def append(path, text):
    data = path.read_bytes() if path.exists() else b""
    path.write_bytes((data + text.encode() + b"\n")[-LIMIT:])


def leak(samples):
    # More than 8 MiB/minute sustained, ignoring small allocator fluctuations.
    if not samples or any(v is None for _, v in samples):
        return None
    elapsed = samples[-1][0] - samples[0][0]
    growth = samples[-1][1] - samples[0][1]
    return growth > max(32*1048576, elapsed*8*1048576/60)


def step(number):
    return dict(kind="research", payload=dict(goal="research public notes",
                urls=["https://example.com/"+str(number)]),
                cost=dict(minutes=1, tool_calls=1, tokens=100))


def recovery(root, stage):
    def fetch(url):
        number = url.rsplit("/", 1)[-1]
        append(root/"attempts", number)
        if number == "1":
            # Kill from another thread, as the SysOp UI does. Calling
            # kill() inside the handler blocks the worker in its
            # announce/status path; under load that exceeded the 1s
            # cancel grace and the step landed cancel_timeout instead
            # of done (observed on a loaded box, CI idle passed).
            threading.Thread(target=home.kill, daemon=True).start()
            deadline = time.monotonic() + 30
            while not home.status()["killed"]:
                if time.monotonic() > deadline:
                    raise Refused("kill-not-persisted")
                time.sleep(0.02)
        if number == "3":
            raise RuntimeError("injected provider failure")
        return "synthetic notes"

    # Disclosed in the receipt: product default grace is 1s, but a
    # loaded machine can take seconds to persist the kill flag
    # (fsync/lock contention), which turned step 1 cancel_timeout
    # instead of done. The soak proves checkpoint/no-replay, not
    # grace timing.
    home = scratch(root, fetch, cancel_grace=15)
    if stage == 1:
        home.enable()
        home.enqueue_goal("research two sources", steps=[step(1), step(2)])
        if home.tick()["status"]["steps"][0]["state"] != "done" or home.tick().get("skipped") != "autonomy stopped":
            raise Refused("kill-not-honoured")
    elif stage == 2:
        if not home.status()["killed"]:
            raise Refused("stop-lost")
        home.enable()
        if home.tick()["status"]["task_state"] != "done":
            raise Refused("resume-failed")
        home.enqueue_goal("research uncertain source", steps=[step(3)])
        if home.tick()["status"]["task_state"] != "provider_failed":
            raise Refused("fault-not-held")
    elif home.tick().get("skipped") != "task held":
        raise Refused("uncertain-replayed")
    if stage < 3:
        os._exit(40+stage)


def soak(args, m, root):
    log = root/"ticks.log"
    m.update(cancel_grace_seconds=15, restarts=0, completed=0, parked=0, failed=0, heartbeat_ticks=0,
             scheduler_ticks=0, workload="synthetic", clock="elapsed" if args.real else "accelerated")
    if not 1 <= args.seconds <= 86400:
        raise Refused("duration-out-of-range")
    for stage in (1, 2):
        child = multiprocessing.get_context("spawn").Process(target=recovery, args=(root, stage))
        child.start()
        child.join(90)
        if child.is_alive():
            child.kill()
            child.join()
        if child.exitcode != 40+stage:
            raise Refused("checkpoint-stage-"+str(stage))
    recovery(root, 3)
    attempts = (root/"attempts").read_text().splitlines()
    m["attempts"] = [attempts.count(str(n)) for n in (1, 2, 3)]
    if attempts != ["1", "2", "3"]:
        raise Refused("replay-or-missing-step")
    m.update(restarts=2, completed=2, parked=1, injected_provider_failures=1)
    work = root/"steady"
    work.mkdir()
    home = scratch(work)
    home.enable()
    epoch = int(time.time())
    home.scheduler.add(make_schedule("proof", "interval", {}, every_seconds=60, now=epoch-60))
    start = time.monotonic()
    samples = []
    seconds = args.seconds if args.real else 180
    elapsed = 0
    while elapsed < seconds:
        now = epoch + int(elapsed)
        m["scheduler_ticks"] += len(home.scheduler.tick(now))
        if not m["heartbeat_ticks"] % 10:
            home.enqueue_goal("research notes", steps=[step(4)], key="proof-"+str(m["heartbeat_ticks"]), due_at=now)
        result = home.tick(now=now)
        if result.get("goals_heartbeat") is None:
            raise Refused("missing-heartbeat")
        if not m["heartbeat_ticks"] % 10:
            if result["status"]["task_state"] != "done":
                m["failed"] += 1
                raise Refused("steady-work-failed")
            m["completed"] += 1
        m["heartbeat_ticks"] += 1
        samples.append((elapsed, rss(os.getpid())))
        append(log, str(now))
        if args.real:
            time.sleep(max(0, min(30, seconds-(time.monotonic()-start))))
            elapsed = time.monotonic()-start
        else:
            elapsed += 30
    samples.append((elapsed, rss(os.getpid())))
    values = [v for _, v in samples if v is not None]
    m.update(seconds=round(elapsed, 2), memory_start=samples[0][1], memory_end=samples[-1][1],
             memory_peak=max(values, default=None), leak_flag=leak(samples),
             log_bytes=log.stat().st_size, journal_bytes=sum(p.stat().st_size for p in root.rglob("*.jsonl")))
    if m["leak_flag"] or m["journal_bytes"] > 32*1024**2 or (args.real and m["leak_flag"] is None):
        raise Refused("memory-or-journal-budget")


def fracture(root, boundary):
    from node import dispatch, ledger
    from unittest.mock import patch

    def stop():
        os._exit(71)

    def fetch(url):
        append(root/"attempt", "handler")
        if boundary == "handler":
            stop()
        return "synthetic notes"

    home = scratch(root, fetch)
    home.enable()
    home.enqueue_goal("research one source", steps=[step(1)])
    original_claim = dispatch.claim
    write = ledger.Ledger._write

    def claim(*args):
        original_claim(*args)
        if boundary == "claim":
            stop()

    def before_write(self, entries, kind, *args):
        if boundary == "ledger" and kind == "result":
            stop()
        return write(self, entries, kind, *args)

    with patch.object(dispatch, "claim", claim), patch.object(ledger.Ledger, "_write", before_write):
        if boundary == "sign":
            with patch.object(dispatch.envelope_mod, "make_result", side_effect=lambda *a, **kw: stop()):
                home.tick()
        else:
            home.tick()


def recovery_status(result):
    state = result["status"]["task_state"]
    if not state or result.get("skipped") != "task held" or state in ("running","thinking","speaking"):
        raise Refused("stale-presence")
    return dict(task_state=state)


def crashes(root):
    matrix = {}
    for boundary in ("claim", "handler", "sign", "ledger"):
        work = root/boundary
        work.mkdir(parents=True)
        child = multiprocessing.get_context("spawn").Process(target=fracture, args=(work, boundary))
        child.start()
        child.join(60)
        if child.is_alive():
            child.kill()
            child.join()
        if child.exitcode != 71:
            raise Refused("missed-injection-"+boundary)
        marker = work/"attempt"
        home = scratch(work, lambda url: append(marker, "duplicate"))
        home.tick()
        again = home.tick()
        attempts = len(marker.read_text().splitlines()) if marker.exists() else 0
        if attempts != int(boundary != "claim") or again.get("skipped") != "task held":
            raise Refused("unexpected-recovery-"+boundary+"-"+str(again.get("skipped")))
        matrix[boundary] = dict(attempts=attempts, held=True, home=recovery_status(again))
    return matrix


def pressure(root):
    """Inject readiness signals before claim. No retry of executed work."""
    import errno
    from node.workspace_queue import WorkspaceQueue
    q = WorkspaceQueue()
    report = {}
    for fault, pattern in {"slow":[1,0], "down":[1,1,0], "flap":[1,0,1,0],
                           "disk":[1,0], "ahead":[1,0], "behind":[1,0]}.items():
        q.enqueue("local", fault)
        cpu = time.process_time()
        times = []
        events = []
        healthy = 0
        for bad in pattern + [0]:
            times.append(time.monotonic())
            try:
                delta = {"ahead":3600, "behind":-3600}.get(fault, 0) if bad else 0
                if abs(delta) > 60:
                    raise OSError("clock jump")
                if bad and fault == "disk":
                    raise OSError(errno.ENOSPC, "fixture")
                if bad:
                    raise TimeoutError() if fault == "slow" else ConnectionError()
                healthy += 1
            except OSError:
                healthy = 0
                events.append("parked")
                append(root/"pressure.log", fault+" parked")
            if healthy == 2:
                claimed = q.claim("local")
                if not claimed or claimed["job_id"] != fault:
                    raise Refused("lost-backlog")
                q.complete("local", fault)
                events.append("recovered")
                append(root/"pressure.log", fault+" recovered")
                break
            # Sleep to a monotonic deadline, not once: Windows timer
            # quantization (~15.6ms) can wake a single 25ms sleep early,
            # and the 20ms floor below would refuse the fixture itself.
            # Re-sleeping the remainder keeps polls genuinely spaced
            # (backpressure, no busy loop) on quantized timers too.
            deadline = times[-1] + .025
            while time.monotonic() < deadline:
                time.sleep(deadline - time.monotonic())
        intervals = [b-a for a, b in zip(times, times[1:])]
        if healthy != 2 or min(intervals) < .02:
            raise Refused("backpressure-loop")
        report[fault] = dict(events=events, polls=len(times),
                             min_interval_ms=round(1000*min(intervals), 3),
                             cpu_ms=round(1000*(time.process_time()-cpu),3))
    return report


def day(root):
    """Virtual minutes. Real scheduler and queue, synthetic completions only."""
    import psutil
    from collections import Counter
    from node.workspace_queue import WorkspaceQueue
    process = psutil.Process()
    handles = process.num_handles if os.name == "nt" else process.num_fds
    samples = []
    queue = WorkspaceQueue()
    home = scratch(root)
    home.enable()
    epoch = 1800000000
    home.scheduler.add(make_schedule("day", "interval", {}, every_seconds=60, now=epoch-60))
    ticks = beats = 0
    kinds = Counter()
    seen = set()
    for minute in range(1440):
        now = epoch + minute*60
        ticks += len(home.scheduler.tick(now))
        if minute % 60 == 0 and home.goals.heartbeat(now=now).get("silent") is True:
            beats += 1
        if minute % 60 == 0:
            samples.append((process.memory_info().rss, handles()))
        if minute % 144 == 0:
            for i in range(50):
                queue.enqueue("fixture", str(minute*50+i), ("research","code","render","chat")[(minute//144*50+i)%4])
        job = queue.claim("fixture")
        if job:
            key = job["job_id"]
            if key in seen or queue.complete("fixture", key)["state"] != "done":
                raise Refused("queue-replay")
            seen.add(key)
            kinds[job["kind"]] += 1
    samples.append((process.memory_info().rss, handles()))
    if len(seen) != 500 or beats != 24 or ticks != 1440:
        raise Refused("virtual-day-incomplete")
    return dict(kinds=dict(kinds), workload="fixture-queue-only", virtual_hours=24,
                ticks=ticks, heartbeats=beats, samples=len(samples),
                bytes_per_minute=(samples[-1][0]-samples[0][0])/1440,
                handles_delta=samples[-1][1]-samples[0][1], peak_handles=max(h for _,h in samples))


def probe(args, m):
    with tempfile.TemporaryDirectory() as temp:
        soak(args, m, Path(temp))
        if not args.real:
            m["day"] = day(Path(temp)/"day")
            m["injected_readiness"] = pressure(Path(temp))
            m["crashes"] = crashes(Path(temp)/"faults")


def main(argv=None):
    run("soak", probe, argv)


if __name__ == "__main__":
    main()
