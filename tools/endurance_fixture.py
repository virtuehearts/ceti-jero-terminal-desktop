"""Accelerated hourly fixture in a dedicated scratch folder. No production pruning."""
from pathlib import Path
import json
import tracemalloc
from node import heartbeat, scheduler
from node.envelope import canonical, sha256_hex
from node.ledger import Ledger, GENESIS

START = 1798779600
DAY = 24
DISK_LIMIT = 512 * 1024
MEMORY_LIMIT = 8 * 1024**2


def run(folder, hours):
    if not 1 <= hours <= 24*60:
        raise ValueError("Use 1 to 1440 simulated hours")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/"checkpoint.json"
    if path.exists():
        state = json.loads(path.read_bytes())
        if state.pop("checksum") != sha256_hex(state) or hours < state["beats"]:
            raise ValueError("Invalid fixture checkpoint")
    else:
        if any(folder.iterdir()):
            raise ValueError("Use an empty fixture directory")
        state = dict(beats=0, fires=0, done=0, queue=["job-0"], head=GENESIS,
                     next_run=START+21600, daily=[], history=[])
    schedule = scheduler.Scheduler(folder/"schedule.json")
    spec = scheduler.make_schedule("fixture","interval",{},every_seconds=21600,now=START)
    spec["next_run"] = state["next_run"]
    schedule.schedules = [spec]
    store = heartbeat.HeartbeatStore(folder/"beat.json")
    ledger = Ledger(folder/"fixture-ledger.jsonl")
    if not ledger.verify()[0] or [e["hash"] for e in ledger.entries()] != state["history"]:
        raise ValueError("Fixture ledger and checkpoint disagree")
    tracemalloc.start()
    try:
        for i in range(state["beats"]+1,hours+1):
            now = START+i*3600
            due = schedule.tick(now)
            if len(due) != int(i%6 == 0):
                raise ValueError("Scheduler drift")
            state["queue"].append(f"job-{i}")
            completed = state["queue"].pop(0)
            if completed != f"job-{i-1}" or len(state["queue"]) != 1:
                raise ValueError("Queue drift")
            beat = heartbeat.beat(queued=1,due=len(due),disk_free_gb=30,now=now)
            state["daily"].append(sha256_hex([completed,beat]))
            state.update(beats=i,done=state["done"]+1,fires=state["fires"]+len(due),
                         next_run=spec["next_run"])
            if i%DAY == 0:
                entry = ledger.append("fixture-day",sha256_hex(state["daily"]),{"hour":i},now=now)
                state["head"] = entry["hash"]
                state["history"].append(entry["hash"])
                state["daily"].clear()
            if i%DAY == 0 or i == hours:
                store.save(beat)
                if store.load() != beat or not ledger.verify()[0]:
                    raise ValueError("Heartbeat or ledger drift")
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(canonical(dict(state,checksum=sha256_hex(state))))
                tmp.replace(path)
                size = sum(p.stat().st_size for p in folder.iterdir())
                if size > DISK_LIMIT or len(state["history"]) > 60 or len(state["daily"]) >= DAY:
                    raise ValueError("Fixture storage bound exceeded")
        peak = tracemalloc.get_traced_memory()[1]
        if peak > MEMORY_LIMIT:
            raise ValueError("Fixture memory bound exceeded")
    finally:
        tracemalloc.stop()
    return dict(checkpoint=state,peak_bytes=peak,disk_bytes=sum(p.stat().st_size for p in folder.iterdir()))
