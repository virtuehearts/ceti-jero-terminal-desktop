"""Signed job envelopes and decisions. Transport-agnostic JSON.

An envelope is the unit of approval between nodes: the laptop agent
proposes, an approver (auto policy, Mya, or Jero) signs a decision bound
to the envelope hash, and the executor runs only what a valid decision
covers. The same JSON can travel through the repo directories today and
a relay later; nothing in the format names a transport.

Secrets never belong in an envelope: no API keys, no identity material.
Cloud jobs name provider + model only; keys stay on the laptop.

Verification is strict (Neon trust-core audit): canonical JSON refuses
NaN/Infinity, envelope/decision shapes are allowlisted, hashes and
keys must be lowercase hex of exact length, nonces are colon-free hex,
TTLs are capped, and verify_* re-runs every check make_* enforces —
a directly signed envelope gets no shortcut past cloud-route or
secret-shape validation.
"""

import hashlib
import json
import re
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
    "web_research",
    "media_edit",
    "html_edit",
    "memory_index",
)

# Cloud routes the desktop app already knows (v0.3 online routes).
# Provider is explicit in the signed envelope; there is no fallback.
CLOUD_PROVIDERS = ("amd", "openrouter", "nvidia")

TIERS = ("auto", "mya", "jero")

MAX_TTL_SECONDS = 7 * 86400
_ENVELOPE_KEYS = {
    "schema", "job_type", "proposer", "proposer_public_key", "payload",
    "payload_hash", "cost", "depends_on", "created_at", "expires_at",
    "nonce", "envelope_hash", "signature",
}
_DECISION_KEYS = {
    "schema", "envelope_hash", "verdict", "role", "reason", "approver",
    "approver_public_key", "decided_at", "nonce", "decision_hash",
    "signature",
}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX66 = re.compile(r"^[0-9a-f]{66}$")
_HEX128 = re.compile(r"^[0-9a-f]{128}$")
_NONCE = re.compile(r"^[0-9a-f]{16,64}$")


def canonical(obj):
    # allow_nan=False: NaN/Infinity must never be hashed or signed;
    # they compare False against every policy cap.
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha256_hex(data):
    if isinstance(data, (dict, list)):
        data = canonical(data)
    return hashlib.sha256(data).hexdigest()


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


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
    if cost is not None and not isinstance(cost, dict):
        raise ValueError("cost must be an object")
    if not _is_int(ttl_seconds) or not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
        raise ValueError(
            f"ttl_seconds must be 1..{MAX_TTL_SECONDS}")
    if nonce is not None and not (isinstance(nonce, str)
                                  and _NONCE.match(nonce)):
        raise ValueError("nonce must be 16-64 lowercase hex chars")
    depends = list(depends_on or [])
    if not all(isinstance(d, str) and _HEX64.match(d) for d in depends):
        raise ValueError("depends_on entries must be envelope hashes")
    if job_type == "cloud_inference":
        provider = payload.get("provider")
        if provider not in CLOUD_PROVIDERS:
            raise ValueError(
                f"cloud_inference provider must be one of {CLOUD_PROVIDERS}"
            )
        if not payload.get("model"):
            raise ValueError("cloud_inference payload needs a model id")
    _reject_secret_shaped(payload)
    _reject_secret_shaped(cost or {}, path="cost")
    now = int(time.time() if now is None else now)
    body = {
        "schema": SCHEMA,
        "job_type": job_type,
        "proposer": proposer.node_id,
        "proposer_public_key": proposer.public_key.hex(),
        "payload": payload,
        "payload_hash": sha256_hex(payload),
        "cost": cost or {},
        "depends_on": depends,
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
    """Return (ok, reasons). Checks shape, hashes, signature, expiry,
    and every invariant make_envelope enforces."""
    reasons = []
    if not isinstance(envelope, dict) or envelope.get("schema") != SCHEMA:
        return False, ["bad schema"]
    extra = set(envelope) - _ENVELOPE_KEYS
    if extra:
        reasons.append(f"unknown envelope fields: {sorted(extra)}")
    missing = _ENVELOPE_KEYS - set(envelope)
    if missing:
        reasons.append(f"missing envelope fields: {sorted(missing)}")
    if envelope.get("job_type") not in JOB_TYPES:
        reasons.append("unknown job type")
    payload = envelope.get("payload")
    cost = envelope.get("cost")
    if not isinstance(payload, dict):
        reasons.append("payload must be an object")
        payload = {}
    if not isinstance(cost, dict):
        reasons.append("cost must be an object")
        cost = {}
    try:
        if sha256_hex(payload) != envelope.get("payload_hash"):
            reasons.append("payload hash mismatch")
    except (ValueError, TypeError):
        reasons.append("payload is not canonical JSON (NaN/Infinity?)")
    if not (isinstance(envelope.get("payload_hash"), str)
            and _HEX64.match(envelope["payload_hash"])):
        reasons.append("payload_hash must be a sha256 hex digest")
    if not (isinstance(envelope.get("envelope_hash"), str)
            and _HEX64.match(envelope["envelope_hash"])):
        reasons.append("envelope_hash must be a sha256 hex digest")
    else:
        try:
            if envelope_hash(envelope) != envelope["envelope_hash"]:
                reasons.append("envelope hash mismatch")
        except (ValueError, TypeError):
            reasons.append("envelope is not canonical JSON (NaN/Infinity?)")
    if envelope.get("job_type") == "cloud_inference":
        if payload.get("provider") not in CLOUD_PROVIDERS:
            reasons.append("cloud_inference provider not allowlisted")
        if not payload.get("model"):
            reasons.append("cloud_inference payload needs a model id")
    for label, obj in (("payload", payload), ("cost", cost)):
        try:
            _reject_secret_shaped(obj, path=label)
        except ValueError as exc:
            reasons.append(str(exc))
    depends = envelope.get("depends_on")
    if not isinstance(depends, list) or not all(
            isinstance(d, str) and _HEX64.match(d) for d in depends):
        reasons.append("depends_on must be a list of envelope hashes")
    nonce = envelope.get("nonce")
    if not (isinstance(nonce, str) and _NONCE.match(nonce)):
        reasons.append("nonce must be 16-64 lowercase hex chars")
    pub = envelope.get("proposer_public_key")
    if not (isinstance(pub, str) and _HEX66.match(pub)):
        reasons.append("bad proposer public key")
        pub = ""
    else:
        try:
            if identity_mod.node_id_for_public_key(bytes.fromhex(pub)) \
                    != envelope.get("proposer"):
                reasons.append("proposer id does not match public key")
        except (ValueError, TypeError):
            reasons.append("bad proposer public key")
    signature = envelope.get("signature")
    if not (isinstance(signature, str) and _HEX128.match(signature)):
        reasons.append("bad proposer signature")
    elif pub:
        try:
            signed = canonical(_unsigned(envelope))
        except (ValueError, TypeError):
            reasons.append("envelope is not canonical JSON (NaN/Infinity?)")
        else:
            if not identity_mod.verify(pub, signed, signature):
                reasons.append("bad proposer signature")
    created = envelope.get("created_at")
    expires = envelope.get("expires_at")
    if not _is_int(created) or not _is_int(expires):
        reasons.append("created_at/expires_at must be integers")
    else:
        if expires <= created:
            reasons.append("expires_at must be after created_at")
        if expires - created > MAX_TTL_SECONDS:
            reasons.append("envelope TTL over maximum")
        now = int(time.time() if now is None else now)
        if now > expires:
            reasons.append("expired")
        if created > now + 300:
            reasons.append("created in the future")
    return not reasons, reasons


def approval_card(envelope):
    """Canonical approval rendering, built outside the model
    (Gemini #2): exact action + payload + hashes + nonce + expiry.
    A model-written summary in the payload is shown as data, never
    as the description of what signing authorises."""
    payload = envelope.get("payload") or {}
    try:
        payload_canonical = canonical(payload).decode("utf-8")
    except (ValueError, TypeError):
        payload_canonical = "<payload is not canonical JSON>"
    return {
        "job_type": envelope.get("job_type"),
        "payload_canonical": payload_canonical,
        "payload_hash": envelope.get("payload_hash"),
        "envelope_hash": envelope.get("envelope_hash"),
        "nonce": envelope.get("nonce"),
        "proposer": envelope.get("proposer"),
        "proposer_public_key": envelope.get("proposer_public_key"),
        "depends_on": envelope.get("depends_on") or [],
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
    that role in the local policy config (fail closed). The target
    envelope is verified first; approving an expired or invalid
    envelope is refused here, not discovered at execution."""
    if verdict not in ("approve", "reject"):
        raise ValueError("verdict must be approve or reject")
    if role not in ("mya", "jero"):
        raise ValueError("decision role must be mya or jero")
    now = int(time.time() if now is None else now)
    ok, problems = verify_envelope(envelope, now=now)
    if not ok and not (verdict == "reject" and problems == ["expired"]):
        raise ValueError("refusing to decide invalid envelope: "
                         + "; ".join(problems))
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


def verify_decision(decision, envelope, now=None):
    """Verify a decision against its envelope: shape allowlist,
    decision_hash recomputation, role, decided_at inside the
    envelope's lifetime, signature. `now`, when given, also bounds
    future-dated decisions."""
    reasons = []
    if not isinstance(decision, dict) \
            or decision.get("schema") != DECISION_SCHEMA:
        return False, ["bad decision schema"]
    if not isinstance(envelope, dict) \
            or not (isinstance(envelope.get("envelope_hash"), str)
                    and _HEX64.match(envelope["envelope_hash"])):
        return False, ["envelope has no valid envelope_hash"]
    extra = set(decision) - _DECISION_KEYS
    if extra:
        reasons.append(f"unknown decision fields: {sorted(extra)}")
    missing = _DECISION_KEYS - set(decision)
    if missing:
        reasons.append(f"missing decision fields: {sorted(missing)}")
    if decision.get("envelope_hash") != envelope["envelope_hash"]:
        reasons.append("decision bound to a different envelope")
    if decision.get("verdict") not in ("approve", "reject"):
        reasons.append("bad verdict")
    if decision.get("role") not in ("mya", "jero"):
        reasons.append("bad decision role")
    if not isinstance(decision.get("reason", ""), str):
        reasons.append("decision reason must be a string")
    nonce = decision.get("nonce")
    if not (isinstance(nonce, str) and _NONCE.match(nonce)):
        reasons.append("decision nonce must be 16-64 lowercase hex")
    decision_hash = decision.get("decision_hash")
    if not (isinstance(decision_hash, str) and _HEX64.match(decision_hash)):
        reasons.append("decision_hash must be a sha256 hex digest")
    else:
        body = {k: v for k, v in decision.items()
                if k not in ("signature", "decision_hash")}
        try:
            if sha256_hex(body) != decision_hash:
                reasons.append("decision hash mismatch")
        except (ValueError, TypeError):
            reasons.append("decision is not canonical JSON")
    decided_at = decision.get("decided_at")
    if not _is_int(decided_at):
        reasons.append("decided_at must be an integer")
    else:
        created = envelope.get("created_at")
        expires = envelope.get("expires_at")
        if _is_int(created) and decided_at < created - 300:
            reasons.append("decision predates the envelope")
        if _is_int(expires) and decided_at > expires:
            reasons.append("decision made after envelope expiry")
        if now is not None and decided_at > int(now) + 300:
            reasons.append("decision dated in the future")
    pub = decision.get("approver_public_key")
    if not (isinstance(pub, str) and _HEX66.match(pub)):
        reasons.append("bad approver public key")
        pub = ""
    else:
        try:
            if identity_mod.node_id_for_public_key(bytes.fromhex(pub)) \
                    != decision.get("approver"):
                reasons.append("approver id does not match public key")
        except (ValueError, TypeError):
            reasons.append("bad approver public key")
    signature = decision.get("signature")
    if not (isinstance(signature, str) and _HEX128.match(signature)):
        reasons.append("bad approver signature")
    elif pub:
        try:
            signed = canonical(_unsigned(decision))
        except (ValueError, TypeError):
            reasons.append("decision is not canonical JSON")
        else:
            if not identity_mod.verify(pub, signed, signature):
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


# Key names that mark a secret wherever they appear, matched after
# normalising case and separators so "api-key", "OpenAI_API_Key",
# and "hf_token" are all caught (Neon trust-core).
_SECRET_KEY_PARTS = (
    "api_key", "apikey", "access_token", "auth_token", "bearer",
    "secret", "password", "passwd", "private_key", "identity_dat",
    "credential", "authorization", "hf_token", "session_key",
    "signing_key",
)
_SECRET_EXACT = {"token", "key", "auth", "cookie", "session"}


def _secret_shaped_key(key):
    normalized = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
    if normalized in _SECRET_EXACT:
        return True
    compact = normalized.replace("_", "")
    return any(part.replace("_", "") in compact for part in _SECRET_KEY_PARTS)


_SECRET_VALUE = re.compile(
    r"(?i)(?:\bbearer\s+\S{8,}|\b(?:gh[pousr]_|github_pat_|sk-|hf_)[\w-]{16,}"
    r"|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
    r"|\b(?:password|access[_-]?token|api[_-]?key)\s*[:=]\s*\S{6,})")


def _reject_secret_shaped(obj, path="payload", _depth=0):
    if isinstance(obj, str) and _SECRET_VALUE.search(obj):
        raise ValueError("Secret-shaped value refused")
    if _depth > 32:
        raise ValueError(f"{path}: nested too deeply to audit for secrets")
    if isinstance(obj, dict):
        for key, value in obj.items():
            if _SECRET_VALUE.search(str(key)):
                raise ValueError("Secret-shaped field refused")
            if _secret_shaped_key(key):
                raise ValueError(
                    f"{path}.{key}: secrets never belong in an envelope; "
                    "keys stay in local laptop config")
            _reject_secret_shaped(value, f"{path}.{key}", _depth + 1)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            _reject_secret_shaped(value, f"{path}[{i}]", _depth + 1)
