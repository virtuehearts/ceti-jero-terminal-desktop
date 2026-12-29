"""Local SIM scan supervisor. Network reads can only prepare signed proposals."""
import json
import os
import threading
import time

from . import envelope, nodeb_auto as auto

STATE = threading.RLock()
SCAN = threading.Lock()


def audit(path, event, **fields):
    # Only callers' fixed event codes, numeric limits and local ticket hashes.
    with STATE:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.with_name("sysop-audit.log").open("a", encoding="utf8") as f:
            f.write(json.dumps(dict(ts=int(time.time()), event=event,
                                    rail="SIMULATED", **fields)) + "\n")
            f.flush()
            os.fsync(f.fileno())


def configure(path, raw=None, stop=False):
    with STATE:
        old = auto.load_config(path)
        if stop:
            raw = dict(old, auto_scan=False)
        cfg = auto.save_config(path, raw)
        audit(path, "enabled" if cfg["auto_scan"] else "stopped",
              per_job=cfg["max_sats_per_job"], daily=cfg["max_sats_per_day"],
              concurrency=cfg["max_in_flight"], seconds=cfg["max_queue_seconds"])
        return cfg


def tickets(dispatch):
    for e in dispatch.transport.pending():
        p = e.get("payload")
        if (isinstance(p, dict) and p.get("plugin") == "node.b/1"
                and p.get("rail") == "SIMULATED"
                and e.get("proposer") == dispatch.identity.node_id
                and envelope.verify_envelope(e)[0]
                and not dispatch.transport.decision_for(e["envelope_hash"])):
            yield dict(ticket=e["envelope_hash"], op=p["op"], job=p["job"],
                       amount=p["amount_sats"], expires=e["expires_at"])


def exposure(dispatch):
    # Count all signed bid proposals for 24h, even declined or expired ones.
    total = 0
    for e in dispatch.transport.proposals():
        p = e.get("payload")
        if (isinstance(p, dict) and p.get("plugin") == "node.b/1"
                and p.get("op") == "bid" and e.get("proposer") == dispatch.identity.node_id
                and e["created_at"] > time.time() - 86400
                and envelope.verify_envelope(e, now=e["created_at"])[0]):
            total += p["amount_sats"]
    return total


class Stopped(Exception):
    pass


def scan(path, market, clock=time.monotonic):
    """One desktop scanner. Never hold the settings lock during daemon I/O."""
    start = clock()
    actions = []
    if not SCAN.acquire(False):
        return dict(ok=False, detail="Scan already running.", actions=[])
    original = market.request
    try:
        cfg = auto.load_config(path)
        if not cfg["auto_scan"]:
            raise Stopped("Auto off")
        audit(path, "scan")

        def checkpoint():
            if auto.load_config(path) != cfg:
                raise Stopped("Auto stopped or caps changed")
            if clock() - start >= cfg["max_queue_seconds"]:
                raise Stopped("Queue time cap reached")

        def read(endpoint, body=None):
            if body is not None:
                raise Stopped("Automatic publishing refused")
            checkpoint()
            result = original(endpoint)
            checkpoint()
            return result

        market.request = read
        market.connect()
        jobs = read("/jobs")["jobs"]
        waiting = list(tickets(market.dispatch))
        used = exposure(market.dispatch)
        for job in jobs:
            checkpoint()
            if len(waiting) >= cfg["max_in_flight"]:
                raise Stopped("In-flight cap reached")
            if job.get("state") not in ("POSTED", "BIDDING", "NEGOTIATING", "OPEN"):
                continue
            key = job["job_id"]
            if any(r["job"] == key for r in waiting):
                continue
            # Classify signed post data only. Do not route a bid as accepted work.
            post = market.thread(key)[0]
            if post["sender"] == market.me:
                continue
            verdict = auto.evaluate({"post": post["payload"]}, cfg, used)
            amount = verdict.get("price_sats")
            if verdict["action"] == "pass":
                continue
            if not cfg["auto_bid"] or not amount:
                actions.append(dict(job_id=key, action="review", detail=verdict["reason"]))
                continue
            if verdict["action"] == "park":
                audit(path, "cap_park", amount=amount)
            plan = market.plan(dict(op="bid", job=key, amount=amount))
            with STATE:
                checkpoint()
                if len(list(tickets(market.dispatch))) >= cfg["max_in_flight"]:
                    raise Stopped("In-flight cap reached")
                draft = market.park(plan)
                waiting.append(dict(job=key))
                used += amount
                audit(path, "parked", ticket=draft["ticket"], amount=amount)
                actions.append(dict(action="parked", job_id=key, price_sats=amount,
                                    detail=verdict["reason"], ticket=draft["ticket"]))
        return dict(ok=True, actions=actions, detail=f"Scanned {len(jobs)} SIM jobs. "
                    f"{len(actions)} for review. No automatic publication.")
    except Stopped as error:
        audit(path, "checkpoint_stop", reason=str(error))
        return dict(ok=False, actions=actions, detail=str(error))
    except Exception:
        audit(path, "scan_failed")
        return dict(ok=False, actions=actions, detail="Cannot verify local SIM board. Check node.b and pending reviews.")
    finally:
        market.request = original
        SCAN.release()
