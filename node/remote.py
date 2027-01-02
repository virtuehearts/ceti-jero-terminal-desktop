"""Remote workbench access (0.9.8): ceti-node primary, tunnel optional.

Branch split (Jero, 2026-12-26):
  Desktop = full branch (workbench, renders, dev, skills, queue,
            music, WhatsApp, GPU) — the remote host.
  Android = lite branch (TTS + local 3B heretic chat, node-to-node
            job compose/status, explicit cloud API routes, offline
            queue). No feature creep on Android.

Remote jobs travel as signed ceti-node envelopes: phone/other node
signs, laptop polls its transport (no inbound ports required),
policy tiers enforced outside the model, protected work pending
owner-only local approval, uncertain outcomes park in review.
Cloudflare Tunnel is an optional authenticated UI path only;
hostname/token are Jero-supplied on the laptop, never in the repo,
and the tunnel URL is never public unauthenticated.
"""

import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

from . import envelope as envelope_mod
from . import identity as identity_mod
from . import policy as policy_mod
from .dispatch import DispatchRefused

REMOTE_JOB_TYPES = ("render_batch", "research", "web_research", "dev_task",
                    "schedule", "cloud_inference", "custom",
                    "publish", "spend", "destructive")
CLOUD_PROVIDERS = ("openrouter", "nvidia", "amd")


class RemoteRefused(Exception):
    pass


class PairingAuth:
    """Pairing code + identity-signature challenge sessions.

    Codes expire, attempts are capped, sessions expire, only token
    hashes are stored, every event can audit to the ledger.
    """

    def __init__(self, audit=None, code_ttl=300, session_ttl=86400,
                 max_attempts=5, clock=time.time):
        self.audit = audit
        self.code_ttl = code_ttl
        self.session_ttl = session_ttl
        self.max_attempts = max_attempts
        self.clock = clock
        self._code = None
        self._sessions = {}   # token_hash -> {node_id, expires}
        self._challenges = {}  # nonce -> expires

    def _log(self, kind, detail):
        if self.audit is not None:
            self.audit(kind, detail)

    def new_pairing_code(self, now=None):
        now = self.clock() if now is None else now
        code = f"{secrets.randbelow(100000000):08d}"
        self._code = {"hash": hashlib.sha256(code.encode()).hexdigest(),
                      "expires": now + self.code_ttl, "attempts": 0}
        self._log("remote_pairing_code", {"expires": int(now + self.code_ttl)})
        return code  # shown locally on laptop only, never logged

    def pair(self, code, node_id, now=None):
        now = self.clock() if now is None else now
        if self._code is None or now > self._code["expires"]:
            raise RemoteRefused("pairing code expired; generate a new one")
        self._code["attempts"] += 1
        if self._code["attempts"] > self.max_attempts:
            self._code = None
            raise RemoteRefused("too many pairing attempts; code voided")
        if not hmac.compare_digest(
                hashlib.sha256(str(code).encode()).hexdigest(),
                self._code["hash"]):
            self._log("remote_pair_failed", {"node_id": node_id})
            raise RemoteRefused("wrong pairing code")
        self._code = None
        token = secrets.token_urlsafe(32)
        self._sessions[hashlib.sha256(token.encode()).hexdigest()] = {
            "node_id": node_id, "expires": now + self.session_ttl}
        self._log("remote_paired", {"node_id": node_id})
        return token

    def challenge(self, now=None):
        now = self.clock() if now is None else now
        nonce = secrets.token_hex(16)
        self._challenges[nonce] = now + 300
        return nonce

    def verify_challenge(self, public_key_hex, nonce, signature_hex,
                         now=None):
        now = self.clock() if now is None else now
        expires = self._challenges.pop(nonce, None)
        if expires is None or now > expires:
            return False
        return identity_mod.verify(
            public_key_hex, f"ceti-remote-challenge:{nonce}".encode(),
            signature_hex)

    def check_session(self, token, now=None):
        now = self.clock() if now is None else now
        if not token:
            return None
        session = self._sessions.get(
            hashlib.sha256(str(token).encode()).hexdigest())
        if session is None or now > session["expires"]:
            return None
        return session

    def revoke(self, token):
        self._sessions.pop(
            hashlib.sha256(str(token).encode()).hexdigest(), None)


class RemoteJobs:
    """Node-to-node signed job intake on the laptop (remote host)."""

    def __init__(self, dispatch, allowlist=(), audit=None):
        self.dispatch = dispatch
        self.allowlist = set(allowlist)  # proposer public keys hex
        self.audit = audit

    def _log(self, kind, detail):
        if self.audit is not None:
            self.audit(kind, detail)

    def submit(self, envelope, handler=None, now=None):
        """Verify + tier + (execute auto / park pending) a remote job.

        Returns {status: done|pending|review, tier, hash, ...}.
        Replay of a terminal envelope is refused by dispatch/claim.
        """
        ok, problems = envelope_mod.verify_envelope(envelope, now=now)
        if not ok:
            raise RemoteRefused("envelope invalid: " + "; ".join(problems))
        proposer = envelope.get("proposer_public_key", "")
        if self.allowlist and proposer not in self.allowlist:
            self._log("remote_refused", {"reason": "not allowlisted"})
            raise RemoteRefused("proposer node not on allowlist")
        if envelope["job_type"] not in REMOTE_JOB_TYPES:
            raise RemoteRefused(
                f"job type {envelope['job_type']!r} not remote-eligible")
        if envelope["job_type"] == "cloud_inference":
            payload = envelope.get("payload") or {}
            if payload.get("provider") not in CLOUD_PROVIDERS \
                    or not payload.get("model"):
                raise RemoteRefused(
                    "cloud route must name explicit provider + model; "
                    "no silent switching")
        tier, reasons = policy_mod.classify(
            envelope, self.dispatch.policy)
        # Persist proposal first: laptop polls, work is never lost
        # even when it parks pending/review.
        existing = self.dispatch.transport.result_for(
            envelope["envelope_hash"])
        if existing and existing.get("status") in (
                "done", "failed", "rejected"):
            raise RemoteRefused(
                f"replay refused: already {existing['status']}")
        self.dispatch.transport.put_proposal(envelope)
        self._log("remote_proposal",
                  {"hash": envelope["envelope_hash"][:12], "tier": tier,
                   "job_type": envelope["job_type"]})
        if tier != "auto":
            return {"status": "pending", "tier": tier,
                    "hash": envelope["envelope_hash"],
                    "reasons": reasons,
                    "note": "owner-only local approval required"
                    if tier == "jero" else "mya-tier approval required"}
        if handler is None:
            return {"status": "queued", "tier": tier,
                    "hash": envelope["envelope_hash"]}
        try:
            detail, env, result = self.dispatch.run(
                envelope["job_type"], envelope["payload"],
                envelope.get("cost") or {}, handler,
                local_owner=False, envelope=envelope, now=now,
                remote_keys=self.allowlist)
        except DispatchRefused as exc:
            return {"status": "review", "tier": tier,
                    "hash": envelope["envelope_hash"],
                    "note": str(exc)[:200]}
        return {"status": "done", "tier": tier,
                "hash": envelope["envelope_hash"],
                "result_hash": result["result_hash"], "detail": detail}


def tunnel_command(hostname, local_port=8765, token_env="CF_TUNNEL_TOKEN"):
    """cloudflared argv for the optional authenticated UI tunnel.

    Token comes from the laptop environment only — never argv,
    never the repo. Returns (argv, env_names) without any secret.
    """
    if not hostname or "://" in hostname or "/" in hostname:
        raise ValueError("hostname must be a bare host, Jero-supplied")
    return (["cloudflared", "tunnel", "--no-autoupdate", "run",
             "--token", f"${{{token_env}}}",
             "--url", f"http://127.0.0.1:{int(local_port)}"],
            {"hostname": hostname, "token_env": token_env,
             "note": "authenticated UI only; pairing required"})


def offline_queue_entry(job_type, payload, cost=None):
    """Android lite offline compose: queued locally, signed on sync."""
    if job_type not in REMOTE_JOB_TYPES:
        raise ValueError(f"job type {job_type!r} not remote-eligible")
    return {"job_type": job_type, "payload": payload,
            "cost": cost or {}, "state": "offline-queued"}

def proposal_label(envelope):
    """Phone UX label (improvement 4): pending, never auto-approved."""
    kind = (envelope or {}).get("job_type", "job")
    return f"from phone, needs desktop approval — {kind}"

def dedupe_offline(entries):
    """Offline proposals submit once; duplicate nonce refused."""
    seen, accepted, refused = set(), [], []
    for entry in entries or []:
        nonce = (entry or {}).get("nonce")
        if not nonce or nonce in seen:
            refused.append(entry)
        else:
            seen.add(nonce)
            accepted.append(entry)
    return accepted, refused
