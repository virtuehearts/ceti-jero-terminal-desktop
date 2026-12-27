"""Signed job envelopes and decisions. Transport-agnostic JSON.

An envelope is the unit of approval between nodes: the laptop agent
proposes, an approver (auto policy, Mya, or Jero) signs a decision bound
to the envelope hash, and the executor runs only what a valid decision
covers. The same JSON can travel through the repo directories today and
a relay later; nothing in the format names a transport.

Secrets never belong in an envelope: no API keys, no identity material.
Cloud jobs name provider + model only; keys stay on the laptop.
"""

import hashlib
import json
import secrets
import time

from . import identity as identity_mod

SCHEMA = "ceti-node-job/1"
DECISION_SCHEMA = "ceti-node-decision/1"
RESULT_SCHEMA = "ceti-node-result/1"

JOB_TYPES = (
    "render_batch",
    "kaggle_launch",
    "cloud_inference",
    "research",
    "schedule",
    "publish",
    "spend",
    "destructive",
    "custom",
    "qemu_worker",
    "dev_task",
    "skill_write",
    "image_edit",
    "github_upload",
    "story_edit",
)

# Cloud routes the desktop app already knows (v0.3 online routes).
# Provider is explicit in the signed envelope; there is no fallback.
CLOUD_PROVIDERS = ("amd", "openrouter", "nvidia")

TIERS = ("auto", "mya", "jero")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_hex(data):
    if isinstance(data, (dict, list)):
        data = canonical(data)
    return hashlib.sha256(data).hexdigest()


def make_envelope(
    proposer,
    job_type,
    payload,
    cost=None,
    ttl_seconds=86400,
    depends_on=None,
    now=None,
    nonce=None,
):
    """Build and sign a job envelope. `proposer` is an Identity."""
    if job_type not in JOB_TYPES:
        raise ValueError(f"unknown job type: {job_type}")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if job_type == "cloud_inference":
        provider = payload.get("provider")
        if provider not in CLOUD_PROVIDERS:
            raise ValueError(
                f"cloud_inference provider must be one of {CLOUD_PROVIDERS}"
            )
        if not payload.get("model"):
            raise ValueError("cloud_inference payload needs a model id")
    _reject_secret_shaped(payload)
    now = int(time.time() if now is None else now)
    body = {
        "schema": SCHEMA,
        "job_type": job_type,
        "proposer": proposer.node_id,
        "proposer_public_key": proposer.public_key.hex(),
        "payload": payload,
        "payload_hash": sha256_hex(payload),
        "cost": cost or {},
        "depends_on": list(depends_on or []),
        "created_at": now,
        "expires_at": now + int(ttl_seconds),
        "nonce": nonce or secrets.token_hex(16),
    }
    body["envelope_hash"] = sha256_hex(body)
    body["signature"] = proposer.sign(canonical(_unsigned(body)))
    return body


def _unsigned(envelope):
    return {k: v for k, v in envelope.items() if k != "signature"}


def envelope_hash(envelope):
    return sha256_hex({k: v for k, v in envelope.items() if k not in ("signature", "envelope_hash")})


def verify_envelope(envelope, now=None):
    """Return (ok, reasons). Checks shape, hashes, signature, expiry."""
    reasons = []
    if not isinstance(envelope, dict) or envelope.get("schema") != SCHEMA:
        return False, ["bad schema"]
    if envelope.get("job_type") not in JOB_TYPES:
        reasons.append("unknown job type")
    payload = envelope.get("payload")
    if not isinstance(payload, dict) or sha256_hex(payload) != envelope.get("payload_hash"):
        reasons.append("payload hash mismatch")
    if envelope_hash(envelope) != envelope.get("envelope_hash"):
        reasons.append("envelope hash mismatch")
    pub = envelope.get("proposer_public_key", "")
    try:
        if identity_mod.node_id_for_public_key(bytes.fromhex(pub)) != envelope.get("proposer"):
            reasons.append("proposer id does not match public key")
    except (ValueError, TypeError):
        reasons.append("bad proposer public key")
    if not identity_mod.verify(pub, canonical(_unsigned(envelope)), envelope.get("signature", "")):
        reasons.append("bad proposer signature")
    now = int(time.time() if now is None else now)
    if now > int(envelope.get("expires_at", 0)):
        reasons.append("expired")
    if int(envelope.get("created_at", 0)) > now + 300:
        reasons.append("created in the future")
    return not reasons, reasons


def approval_card(envelope):
    """Canonical approval rendering, built outside the model
    (Gemini #2): exact action + payload + hashes + nonce + expiry.
    A model-written summary in the payload is shown as data, never
    as the description of what signing authorises."""
    payload = envelope.get("payload") or {}
    return {
        "job_type": envelope.get("job_type"),
        "payload_canonical": canonical(payload).decode("utf-8"),
        "payload_hash": envelope.get("payload_hash"),
        "envelope_hash": envelope.get("envelope_hash"),
        "nonce": envelope.get("nonce"),
        "proposer": envelope.get("proposer"),
        "cost": envelope.get("cost") or {},
        "created_at": envelope.get("created_at"),
        "expires_at": envelope.get("expires_at"),
        "signing_authorises": (
            f"exactly this {envelope.get('job_type')} payload, "
            "single-use nonce, until expiry"),
    }


def make_decision(approver, envelope, verdict, role, reason="", now=None):
    """Sign an approve/reject decision bound to the envelope hash.

    `role` is the tier the approver claims ("mya" or "jero"); the
    executor only honours it if the approver's node id is listed for
    that role in the local policy config (fail closed).
    """
    if verdict not in ("approve", "reject"):
        raise ValueError("verdict must be approve or reject")
    if role not in ("mya", "jero"):
        raise ValueError("decision role must be mya or jero")
    now = int(time.time() if now is None else now)
    body = {
        "schema": DECISION_SCHEMA,
        "envelope_hash": envelope["envelope_hash"],
        "verdict": verdict,
        "role": role,
        "reason": reason,
        "approver": approver.node_id,
        "approver_public_key": approver.public_key.hex(),
        "decided_at": now,
        "nonce": secrets.token_hex(16),
    }
    body["decision_hash"] = sha256_hex(body)
    body["signature"] = approver.sign(canonical(_unsigned(body)))
    return body


def verify_decision(decision, envelope):
    reasons = []
    if not isinstance(decision, dict) or decision.get("schema") != DECISION_SCHEMA:
        return False, ["bad decision schema"]
    if decision.get("envelope_hash") != envelope.get("envelope_hash"):
        reasons.append("decision bound to a different envelope")
    if decision.get("verdict") not in ("approve", "reject"):
        reasons.append("bad verdict")
    pub = decision.get("approver_public_key", "")
    try:
        if identity_mod.node_id_for_public_key(bytes.fromhex(pub)) != decision.get("approver"):
            reasons.append("approver id does not match public key")
    except (ValueError, TypeError):
        reasons.append("bad approver public key")
    if not identity_mod.verify(pub, canonical(_unsigned(decision)), decision.get("signature", "")):
        reasons.append("bad approver signature")
    return not reasons, reasons


def make_result(executor, envelope, status, summary, detail=None, now=None):
    now = int(time.time() if now is None else now)
    body = {
        "schema": RESULT_SCHEMA,
        "envelope_hash": envelope["envelope_hash"],
        "status": status,
        "summary": summary,
        "detail": detail or {},
        "executor": executor.node_id,
        "executor_public_key": executor.public_key.hex(),
        "finished_at": now,
    }
    body["result_hash"] = sha256_hex(body)
    body["signature"] = executor.sign(canonical(_unsigned(body)))
    return body


_SECRET_KEYS = {
    "api_key",
    "apikey",
    "access_token",
    "auth_token",
    "bearer_token",
    "secret",
    "password",
    "private_key",
    "identity_dat",
}


def _reject_secret_shaped(obj, path="payload"):
    if isinstance(obj, dict):
        for key, value in obj.items():
            lowered = str(key).lower()
            if lowered in _SECRET_KEYS:
                raise ValueError(
                    f"{path}.{key}: secrets never belong in an envelope; "
                    "keys stay in local laptop config"
                )
            _reject_secret_shaped(value, f"{path}.{key}")
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            _reject_secret_shaped(value, f"{path}[{i}]")
