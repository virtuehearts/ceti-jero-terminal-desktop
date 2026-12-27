"""Crash boundaries for one local node. Never guess a handler's outcome."""
import json
import sqlite3
from contextlib import closing

from . import envelope as signed, identity, policy


class ReviewRequired(RuntimeError):
    pass


class PendingApproval(RuntimeError):
    """Stricter-policy recovered job: park pending owner review
    with the signed proposal saved, never park-forever in review."""
    def __init__(self, job, tier):
        super().__init__(f"{tier}-tier job pending owner approval")
        self.job, self.tier = job, tier


def claim(root, job):
    """Local, cross-process fence shared by live poll and signed dispatch."""
    path = root / "node-state" / "claims.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("""CREATE TABLE IF NOT EXISTS claims(
            proposer TEXT NOT NULL, nonce TEXT NOT NULL, ref TEXT UNIQUE,
            PRIMARY KEY(proposer,nonce))""")
        try:
            db.execute("INSERT INTO claims VALUES(?,?,?)",
                       (job["proposer"], job["nonce"], job["envelope_hash"]))
        except sqlite3.IntegrityError as exc:
            raise ReviewRequired("Already claimed nonce. Check output and ledger before retry.") from exc


def describe(row):
    opts = json.loads(row["options"])
    payload = {"queue_id": row["id"], "options_hash": signed.sha256_hex(opts)}
    if row["kind"] == "image":
        payload.update(prompt=row["body"], images=1, project=opts.get("project", ""))
        return "render_batch", payload, {"images": 1, "gpu_hours": 0.1}
    if row["kind"] == "research":
        payload.update(topic=row["body"])
        return "research", payload, {"minutes": 30}
    if row["kind"] != "vm":
        raise ReviewRequired("Unknown queue job")
    minutes = max(1, (int(opts["seconds"]) + 59) // 60)
    payload.update(task="chamber guest", vcpus=1, ram_mb=2048,
                   time_budget_minutes=minutes, model="heretic",
                   code_sha256=signed.sha256_hex(row["body"].encode()))
    return "qemu_worker", payload, {"minutes": minutes}


def prepare(dispatch, row, *, local_action=False):
    """Persist this pair with the running transition, before publishing either."""
    if row["attempt"]:
        return json.loads(row["attempt"])
    kind, payload, cost = describe(row)
    job = signed.make_envelope(dispatch.identity, kind, payload, cost=cost)
    tier, _ = policy.classify(job, dispatch.policy)
    if kind == "qemu_worker" and not local_action:
        # 0.10: pending owner approval, not park-forever review.
        raise PendingApproval(job, tier if tier != "auto" else "mya")
    decision = None
    if tier != "auto":
        # Only the existing local desktop's bounded, non-repeating VM action.
        if kind != "qemu_worker" or tier != "mya" or row["repeat"]:
            raise PendingApproval(job, tier)
        decision = signed.make_decision(dispatch.identity, job, "approve", "jero",
                                        reason="local desktop queued VM")
    return job, decision


def verify_receipt(dispatch, job, result):
    pub = dispatch.identity.public_key.hex()
    body = signed._unsigned(result)
    digest = {k: v for k, v in body.items() if k != "result_hash"}
    if (result.get("schema") != signed.RESULT_SCHEMA
            or result.get("executor_public_key") != pub
            or result.get("executor") != dispatch.identity.node_id
            or result.get("envelope_hash") != job["envelope_hash"]
            or result.get("detail", {}).get("dry_run")
            or result.get("result_hash") != signed.sha256_hex(digest)
            or not identity.verify(pub, signed.canonical(body), result.get("signature", ""))):
        raise ReviewRequired("Unverified queue result")


def resume(dispatch, row, attempt, handler):
    job, decision = attempt
    ref = job["envelope_hash"]
    bus, ledger = dispatch.transport, dispatch.ledger
    if not ledger.verify()[0]:
        raise ReviewRequired("Ledger verification failed")
    if (job["proposer_public_key"] != dispatch.identity.public_key.hex()
            or not signed.verify_envelope(job, now=job["created_at"])[0]
            or describe(row) != (job["job_type"], job["payload"], job["cost"])):
        raise ReviewRequired("Queue record does not match signed proposal")
    results = [r for r in bus.results() if r.get("envelope_hash") == ref
               and r.get("status") in ("done", "failed", "rejected")
               and not r.get("detail", {}).get("dry_run")]
    if len(results) > 1:
        raise ReviewRequired("Conflicting terminal results")
    if results:
        result = results[0]
        verify_receipt(dispatch, job, result)
        ledger.record_once("result", result["result_hash"],
                           {"envelope": ref, "status": result["status"]})
        if result["status"] != "done":
            raise RuntimeError(result["summary"])
        return result["detail"]["name"]
    if not signed.verify_envelope(job)[0]:
        raise ReviewRequired("Proposal expired. Review before resubmission.")
    bus.put_proposal(job)
    ledger.record_once("proposal", ref, {"job_type": job["job_type"], "via": "queue"})
    if decision:
        tier, _ = policy.classify(job, dispatch.policy)
        if (decision["approver_public_key"] != dispatch.identity.public_key.hex()
                or decision["verdict"] != "approve"
                or decision["role"] not in ("jero", "mya")
                or not signed.verify_decision(decision, job)[0]
                or policy.TIER_RANK.get(decision["role"], -1)
                < policy.TIER_RANK[tier]):
            raise ReviewRequired("Invalid saved queue approval")
        bus.put_decision(decision)
        ledger.record_once("decision", decision["decision_hash"],
                           {"envelope": ref, "verdict": "approve", "role": "jero",
                            "source": "local-queue"})
    detail, _, _ = dispatch.run(job["job_type"], job["payload"], job["cost"],
                                handler, envelope=job, queue_decision=decision)
    return detail["name"]
