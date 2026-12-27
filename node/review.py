"""Review-row in-app resolution (0.10).

Crash-uncertain queue rows park in state='review'. Only the local
owner resolves them, in the desktop UI, with a ledger audit entry:
  mark_done   — owner verified the effect happened; no re-run
  mark_failed — owner verified it did not / accepts failure
  resubmit    — fresh explicit submission: new queued row, fresh
                envelope/nonce; original superseded, never retried
                in place
  cancel      — owner abandons the job
Remote/WhatsApp/model callers can never resolve review rows.
"""
import json
import time

ACTIONS = ("mark_done", "mark_failed", "resubmit", "cancel")


class ReviewRefused(RuntimeError):
    pass


def inspect_row(row):
    attempt = None
    if row.get("attempt"):
        try:
            job, decision = json.loads(row["attempt"])
            from . import envelope as _env
            attempt = {"approval_card": _env.approval_card(job),
                       "envelope_hash": job.get("envelope_hash"),
                       "job_type": job.get("job_type"),
                       "proposer": job.get("proposer"),
                       "nonce": job.get("nonce"),
                       "has_decision": bool(decision)}
        except (ValueError, TypeError):
            attempt = {"unparseable": True}
    return {"id": row["id"], "kind": row["kind"], "state": row["state"],
            "body": str(row["body"])[:300], "note": row.get("note", ""),
            "repeat": row.get("repeat", 0), "attempt": attempt}


def resolve(db, job_id, action, *, owner_local=False, ledger=None,
            note=""):
    """db: sqlite connection with row_factory. Returns outcome dict."""
    if not owner_local:
        raise ReviewRefused(
            "review resolution is local-owner only — never remote, "
            "WhatsApp, or model")
    if action not in ACTIONS:
        raise ReviewRefused(f"unknown review action {action!r}")
    row = db.execute("SELECT * FROM jobs WHERE id=?",
                     (int(job_id),)).fetchone()
    if row is None:
        raise ReviewRefused("no such job")
    row = dict(row)
    if row["state"] not in ("review", "pending"):
        raise ReviewRefused(
            f"job is {row['state']}, not review/pending — nothing "
            "to resolve")
    stamp = time.strftime("%Y-%m-%d %H:%M")
    audit_note = (f"owner {action} {stamp}"
                  + (f": {note[:200]}" if note else ""))
    new_id = None
    if action == "mark_done":
        db.execute("UPDATE jobs SET state='done',note=? WHERE id=?",
                   (audit_note, row["id"]))
    elif action == "mark_failed":
        db.execute("UPDATE jobs SET state='failed',note=?,repeat=0 "
                   "WHERE id=?", (audit_note, row["id"]))
    elif action == "cancel":
        db.execute("UPDATE jobs SET state='cancelled',note=?,repeat=0 "
                   "WHERE id=?", (audit_note, row["id"]))
    else:  # resubmit: fresh row, fresh envelope on next prepare
        new_id = db.execute(
            "INSERT INTO jobs(kind,body,options,due,repeat,state,note) "
            "VALUES(?,?,?,?,0,'queued',?)",
            (row["kind"], row["body"], row["options"], time.time(),
             f"fresh resubmission of review job {row['id']}")).lastrowid
        db.execute("UPDATE jobs SET state='cancelled',note=?,repeat=0 "
                   "WHERE id=?",
                   (audit_note + f" -> new job {new_id}", row["id"]))
    if ledger is not None:
        ledger.append("review_resolution", str(row["id"]),
                      {"action": action, "new_job": new_id,
                       "kind": row["kind"], "by": "jero-local-owner"})
    return {"id": row["id"], "action": action, "new_job": new_id,
            "note": audit_note}
