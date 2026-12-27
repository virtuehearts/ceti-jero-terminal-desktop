"""CETI router authenticated transport (0.9.9).

Same CETI router / ceti-node system for every peer (phone Android
lite, laptop Desktop full, this box): one identity.dat substrate,
one signed-envelope format. Authentication happens BEFORE any IP
disclosure:

  1. Signed announce through the router: node id + public key +
     capabilities. No IP, no hostname — ever (rejected if present).
  2. Mutual nonce challenge: each side signs the other's nonce;
     verified against the allowlisted identity public key.
  3. Relay-only by default: envelopes flow through router
     mailboxes; peers never learn each other's IP.
  4. Direct mode is optional and only after mutual auth AND an
     explicit per-node direct approval; the IP travels inside a
     signed + recipient-encrypted handshake payload, never
     broadcast, never to unauthenticated nodes.
  5. Failed auth: silent drop, rate-limited, ledger-audited.

Per-node state is allow / deny / mute (Jero's Gopher-model
discovery), with per-node service permissions (tts/image/chat/
jobs) checked before a node may use another node's services.

Payload privacy vs the router: envelope JSON can be encrypted to
the recipient public key — ephemeral secp256k1 ECDH, HKDF-SHA256,
AES-256-GCM (cryptography, pinned in requirements). The router
then sees only sender/recipient node ids, size and timing. If
cryptography is unavailable, encryption refuses loudly rather
than sending plaintext under an "encrypted" label.

Live relay proof is still owed: the HTTP client speaks the
documented router API (ROUTER.md); InMemoryRouter implements the
same contract for tests and local two-node work.
"""

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.request
from pathlib import Path

from . import envelope as envelope_mod
from . import identity as identity_mod

ANNOUNCE_SCHEMA = "ceti-router-announce/1"
CHALLENGE_SCHEMA = "ceti-router-challenge/1"
DIRECT_SCHEMA = "ceti-router-direct/1"
SERVICES = ("tts", "image", "chat", "jobs")
PEER_STATES = ("allow", "deny", "mute")
_IP_KEYS = {"ip", "ip_address", "host", "hostname", "address",
            "endpoint", "url", "port"}
DEFAULT_ROUTER_URL = "https://relay.darknet.ca"


class RouterRefused(Exception):
    pass


def _canonical(obj):
    return envelope_mod.canonical(obj)


def _unsigned(obj):
    return {k: v for k, v in obj.items() if k != "signature"}


# ------------------------------------------------------------------
# Announce / challenge primitives
# ------------------------------------------------------------------

def make_announce(identity, capabilities=(), branch="desktop",
                  now=None):
    """Signed announce. Carries NO IP/host fields by construction."""
    now = int(time.time() if now is None else now)
    caps = [c for c in capabilities if c in SERVICES]
    body = {
        "schema": ANNOUNCE_SCHEMA,
        "node_id": identity.node_id,
        "public_key": identity.public_key.hex(),
        "fingerprint": identity.fingerprint,
        "branch": branch,
        "capabilities": caps,
        "announced_at": now,
        "nonce": secrets.token_hex(16),
    }
    body["signature"] = identity.sign(_canonical(body))
    return body


def verify_announce(announce, now=None, max_age=3600):
    reasons = []
    if not isinstance(announce, dict) \
            or announce.get("schema") != ANNOUNCE_SCHEMA:
        return False, ["bad announce schema"]
    _allowed = {"schema", "node_id", "public_key", "fingerprint",
                "branch", "capabilities", "announced_at", "nonce",
                "signature"}
    if set(announce) - _allowed:
        reasons.append("announce carries unknown fields: "
                       f"{sorted(set(announce) - _allowed)}")
    def _leaked(obj, depth=0):
        # Case-insensitive keys, keys scanned as values, depth cap
        # (Neon audit: "IP"/"Host"/dict-key IPs/deep nesting).
        found = set()
        if depth > 8:
            return {"too-deep"}
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(key, str) \
                        and key.lower() in _IP_KEYS:
                    found.add(key.lower())
                found |= _leaked(key, depth + 1)
                found |= _leaked(value, depth + 1)
        elif isinstance(obj, list):
            for value in obj:
                found |= _leaked(value, depth + 1)
        elif isinstance(obj, str):
            import re
            if re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", obj):
                found.add("ipv4-value")
            if re.search(r"(?<![0-9a-fA-F:])(?:[0-9a-fA-F]{1,4}:){2,7}"
                         r"[0-9a-fA-F]{1,4}(?![0-9a-fA-F:])", obj) \
                    or "::" in obj:
                found.add("ipv6-value")
            if "://" in obj or obj.lower().endswith(".onion"):
                found.add("url-value")
        return found
    leaked = _leaked(announce)
    if leaked:
        reasons.append(f"announce carries address fields: {sorted(leaked)}")
    # Branch/capabilities are free-form in a forged announce: pin
    # them to the known vocabulary so neither can smuggle a
    # hostname or address past the key/value scan (0.11.11).
    import re as _re
    if not _re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}",
                         str(announce.get("branch", ""))):
        reasons.append("bad announce branch")
    caps = announce.get("capabilities")
    if not isinstance(caps, list) \
            or any(c not in SERVICES for c in caps):
        reasons.append("bad announce capabilities")
    pub = announce.get("public_key", "")
    if not isinstance(pub, str):
        pub = ""
    try:
        if announce.get("fingerprint") != \
                identity_mod.fingerprint_for_public_key(
                    bytes.fromhex(pub)):
            reasons.append("fingerprint does not match public key")
    except (ValueError, TypeError):
        reasons.append("bad fingerprint")
    try:
        if identity_mod.node_id_for_public_key(
                bytes.fromhex(pub)) != announce.get("node_id"):
            reasons.append("node id does not match public key")
    except (ValueError, TypeError):
        reasons.append("bad public key")
    if not identity_mod.verify(pub, _canonical(_unsigned(announce)),
                               announce.get("signature", "")):
        reasons.append("bad announce signature")
    now = int(time.time() if now is None else now)
    try:
        announced_at = int(announce.get("announced_at", 0))
    except (TypeError, ValueError):
        announced_at = 0
        reasons.append("bad announced_at")
    if now - announced_at > max_age:
        reasons.append("announce stale")
    if announced_at - now > 300:
        reasons.append("announce from the future")
    return not reasons, reasons


def make_challenge(from_identity, to_public_key_hex, now=None):
    now = int(time.time() if now is None else now)
    return {
        "schema": CHALLENGE_SCHEMA,
        "from_node": from_identity.node_id,
        "from_public_key": from_identity.public_key.hex(),
        "to_node": identity_mod.node_id_for_public_key(
            bytes.fromhex(to_public_key_hex)),
        "nonce": secrets.token_hex(32),
        "issued_at": now,
    }


def respond_challenge(identity, challenge):
    """Sign the peer's nonce, bound to both node ids."""
    msg = (f"ceti-router-auth:{challenge['nonce']}:"
           f"{challenge['from_node']}:{identity.node_id}").encode()
    return {
        "schema": CHALLENGE_SCHEMA,
        "nonce": challenge["nonce"],
        "from_node": challenge["from_node"],
        "node_id": identity.node_id,
        "public_key": identity.public_key.hex(),
        "signature": identity.sign(msg),
    }


def _valid_nonce(nonce):
    import re
    return isinstance(nonce, str) and bool(
        re.fullmatch(r"[0-9a-f]{32,128}", nonce))


def verify_response(challenge, response):
    if not isinstance(response, dict) \
            or response.get("nonce") != challenge.get("nonce") \
            or response.get("from_node") != challenge.get("from_node"):
        return False
    pub = response.get("public_key", "")
    try:
        if identity_mod.node_id_for_public_key(
                bytes.fromhex(pub)) != response.get("node_id"):
            return False
    except (ValueError, TypeError):
        return False
    if response.get("node_id") != challenge.get("to_node"):
        return False
    msg = (f"ceti-router-auth:{challenge['nonce']}:"
           f"{challenge['from_node']}:{response['node_id']}").encode()
    return identity_mod.verify(pub, msg, response.get("signature", ""))


# ------------------------------------------------------------------
# Payload encryption to recipient (ECDH + HKDF + AES-256-GCM)
# ------------------------------------------------------------------

def _ecdh_shared(private_value, peer_public_key_hex):
    point = identity_mod.decompress_public_key(
        bytes.fromhex(peer_public_key_hex))
    shared = identity_mod._mul(private_value, point)
    if shared is None:
        raise RouterRefused("ECDH shared point at infinity")
    return shared[0].to_bytes(32, "big")


def _derive_key(shared, ephemeral_pub_hex, recipient_pub_hex):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None,
        info=(f"ceti-router-payload:{ephemeral_pub_hex}:"
              f"{recipient_pub_hex}").encode()).derive(shared)


def encrypt_payload(recipient_public_key_hex, plaintext_bytes):
    """Encrypt bytes to a recipient node public key.

    Returns a JSON-safe dict. Refuses loudly if cryptography is
    unavailable — never plaintext under an encrypted label.
    """
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RouterRefused(
            "payload encryption needs cryptography (pinned); "
            "refusing to send plaintext as encrypted") from exc
    while True:
        ephemeral_value = int.from_bytes(os.urandom(32), "big")
        if 1 <= ephemeral_value < identity_mod._N:
            break
    ephemeral_pub = identity_mod.compressed_public_key(
        ephemeral_value).hex()
    shared = _ecdh_shared(ephemeral_value, recipient_public_key_hex)
    key = _derive_key(shared, ephemeral_pub, recipient_public_key_hex)
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext_bytes, None)
    return {
        "scheme": "secp256k1-ecdh+hkdf-sha256+aes-256-gcm",
        "ephemeral_public_key": ephemeral_pub,
        "nonce": base64.b64encode(nonce).decode(),
        "ciphertext": base64.b64encode(ciphertext).decode(),
    }


def decrypt_payload(identity, sealed):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RouterRefused("decryption needs cryptography") from exc
    if sealed.get("scheme") != "secp256k1-ecdh+hkdf-sha256+aes-256-gcm":
        raise RouterRefused("unknown payload encryption scheme")
    shared = _ecdh_shared(identity._private_value,
                          sealed["ephemeral_public_key"])
    key = _derive_key(shared, sealed["ephemeral_public_key"],
                      identity.public_key.hex())
    return AESGCM(key).decrypt(
        base64.b64decode(sealed["nonce"]),
        base64.b64decode(sealed["ciphertext"]), None)


# ------------------------------------------------------------------
# Peer registry: allow/deny/mute + per-node service permissions
# ------------------------------------------------------------------

class PeerRegistry:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.peers = {}  # public_key_hex -> record
        if self.path and self.path.exists():
            self.peers = json.loads(self.path.read_text("utf-8"))

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.peers, indent=1), "utf-8")
            tmp.replace(self.path)

    def record_announce(self, announce):
        pub = str(announce["public_key"]).lower()
        existing = self.peers.get(pub)
        if existing is not None and isinstance(
                existing.get("last_announce"), (int, float)) \
                and isinstance(announce.get("announced_at"),
                               (int, float)) \
                and announce["announced_at"] < existing["last_announce"]:
            return existing  # replayed older announce: no rollback
        if existing is None and len(self.peers) >= 512:
            return {"node_id": announce.get("node_id"),
                    "state": "deny", "services": [],
                    "direct_allowed": False}  # registry cap
        rec = self.peers.setdefault(pub, {
            "node_id": announce["node_id"], "state": "deny",
            "services": [], "direct_allowed": False,
            "branch": announce.get("branch", ""),
            "capabilities": announce.get("capabilities", []),
        })
        rec["last_announce"] = announce.get("announced_at")
        rec["branch"] = announce.get("branch", rec.get("branch", ""))
        rec["capabilities"] = announce.get("capabilities", [])
        self._save()
        return rec

    def set_state(self, public_key_hex, state, services=None,
                  direct_allowed=None):
        public_key_hex = str(public_key_hex).lower()
        if state not in PEER_STATES:
            raise ValueError(f"state must be one of {PEER_STATES}")
        rec = self.peers.setdefault(public_key_hex, {
            "node_id": identity_mod.node_id_for_public_key(
                bytes.fromhex(public_key_hex)),
            "state": "deny", "services": [],
            "direct_allowed": False})
        rec["state"] = state
        if services is not None:
            bad = set(services) - set(SERVICES)
            if bad:
                raise ValueError(f"unknown services: {sorted(bad)}")
            rec["services"] = list(services)
        if direct_allowed is not None:
            rec["direct_allowed"] = bool(direct_allowed)
        self._save()
        return rec

    def get(self, public_key_hex):
        if not isinstance(public_key_hex, str):
            return None
        return self.peers.get(public_key_hex.lower())

    def state_of(self, public_key_hex):
        rec = self.get(public_key_hex)
        return rec["state"] if rec else "deny"  # fail closed

    def service_allowed(self, public_key_hex, service):
        rec = self.get(public_key_hex)
        return bool(rec and rec["state"] == "allow"
                    and service in rec.get("services", []))

    def direct_allowed(self, public_key_hex):
        rec = self.get(public_key_hex)
        return bool(rec and rec["state"] == "allow"
                    and rec.get("direct_allowed"))


class RateLimiter:
    """Failed-auth rate limit: silent drop after the cap."""

    def __init__(self, max_failures=5, window=300, clock=time.time):
        self.max_failures = max_failures
        self.window = window
        self.clock = clock
        self._failures = {}

    def record_failure(self, key):
        if not isinstance(key, str) or not key:
            return 0
        if len(self._failures) > 4096:
            self._failures.clear()
        now = self.clock()
        hits = [t for t in self._failures.get(key, [])
                if now - t < self.window]
        hits.append(now)
        self._failures[key] = hits
        return len(hits)

    def blocked(self, key):
        if not isinstance(key, str):
            return True
        now = self.clock()
        hits = [t for t in self._failures.get(key, [])
                if now - t < self.window]
        if hits:
            self._failures[key] = hits
        else:
            self._failures.pop(key, None)
        return len(hits) >= self.max_failures


# ------------------------------------------------------------------
# Router transports: in-memory contract + HTTP client
# ------------------------------------------------------------------

class InMemoryRouter:
    """The router contract, in-process. Mailboxes by node id;
    directory holds signed announces only — no IPs anywhere."""

    def __init__(self):
        self.directory = {}   # node_id -> announce
        self.mailboxes = {}   # node_id -> [message]
        self.online = True

    def announce(self, announce):
        ok, reasons = verify_announce(announce)
        if not ok:
            raise RouterRefused("announce refused: " + "; ".join(reasons))
        self.directory[announce["node_id"]] = announce
        return {"ok": True, "peers": list(self.directory.values())}

    def peers(self):
        return list(self.directory.values())

    def send(self, to_node, message):
        if not self.online:
            raise RouterRefused("router unreachable (offline)")
        self.mailboxes.setdefault(to_node, []).append(message)
        return {"ok": True, "queued": len(self.mailboxes[to_node])}

    def poll(self, node_id):
        if not self.online:
            raise RouterRefused("router unreachable (offline)")
        msgs = self.mailboxes.pop(node_id, [])
        return msgs


class HttpRouterTransport:
    """Router API client. Endpoint Jero-configurable on the laptop
    (default relay.darknet.ca); token from environment only."""

    def __init__(self, base_url=DEFAULT_ROUTER_URL,
                 token_env="CETI_ROUTER_TOKEN", timeout=15):
        # Exact scheme/host parse (Neon): prefix checks accepted
        # http://127.0.0.1.evil.com / localhost@evil.com.
        from urllib.parse import urlparse as _up
        parsed = _up(base_url)
        local = parsed.hostname in ("127.0.0.1", "localhost")
        if not ((parsed.scheme == "https" and parsed.hostname)
                or (parsed.scheme == "http" and local)) \
                or parsed.username or parsed.password:
            raise ValueError("router URL must be https (or local http)")
        self.base_url = base_url.rstrip("/")
        self.token_env = token_env
        self.timeout = timeout

    def _call(self, path, payload):
        headers = {"Content-Type": "application/json"}
        token = os.environ.get(self.token_env)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload).encode(), headers=headers,
            method="POST")
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers,
                                 newurl):
                return None
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise RouterRefused("router response too large")
                return json.loads(raw.decode())
        except RouterRefused:
            raise
        except (OSError, ValueError) as exc:
            raise RouterRefused(f"router unreachable: {exc}") from exc

    def announce(self, announce):
        return self._call("/router/announce", announce)

    def peers(self):
        return self._call("/router/peers", {}).get("peers", [])

    def send(self, to_node, message):
        return self._call("/router/send",
                          {"to_node": to_node, "message": message})

    def poll(self, node_id):
        return self._call("/router/poll",
                          {"node_id": node_id}).get("messages", [])


def router_config(env=None):
    """Endpoint config: laptop env wins, never a hardcoded secret."""
    env = os.environ if env is None else env
    return {
        "url": env.get("CETI_ROUTER_URL", DEFAULT_ROUTER_URL),
        "token_env": "CETI_ROUTER_TOKEN",
        "mode": env.get("CETI_ROUTER_MODE", "relay"),  # relay|direct
        "note": "relay-only default; direct only after mutual auth "
                "+ per-node approval",
    }


# ------------------------------------------------------------------
# Router client: announce, mutual auth, relay send/poll, direct
# ------------------------------------------------------------------

class RouterClient:
    def __init__(self, identity, transport, registry=None,
                 audit=None, branch="desktop", capabilities=(),
                 outbox_path=None, clock=time.time):
        self.identity = identity
        self.transport = transport
        self.registry = registry or PeerRegistry()
        self.audit = audit
        self.branch = branch
        self.capabilities = capabilities
        self.outbox_path = Path(outbox_path) if outbox_path else None
        self.clock = clock
        self.sessions = {}  # public_key_hex -> {node_id, since}
        self._pending = {}
        self._seen_nonces = {}  # nonce -> expiry (challenge replay)
        self.rate = RateLimiter(clock=clock)
        self._seen = set()
        self._outbox = []
        if self.outbox_path and self.outbox_path.exists():
            # Kill mid-save can leave a partial last line (0.11.6):
            # drop malformed lines audited, never crash construction
            # or replay them. Signed-entry check still gates flush.
            for line in self.outbox_path.read_text(
                    "utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    self._outbox.append(json.loads(line))
                except ValueError:
                    self._log("router_outbox_dropped",
                              {"reason": "malformed line after crash"})

    def _log(self, kind, detail):
        if self.audit is not None:
            self.audit(kind, detail)

    # -- discovery -------------------------------------------------
    def announce(self):
        announce = make_announce(self.identity, self.capabilities,
                                 branch=self.branch,
                                 now=int(self.clock()))
        result = self.transport.announce(announce)
        for peer in result.get("peers", []):
            ok, _ = verify_announce(peer, now=int(self.clock()))
            if ok and peer["node_id"] != self.identity.node_id:
                self.registry.record_announce(peer)
        self._log("router_announce", {"node_id": self.identity.node_id})
        return announce

    def discover(self):
        found = []
        for peer in self.transport.peers():
            ok, _ = verify_announce(peer, now=int(self.clock()))
            if ok and peer["node_id"] != self.identity.node_id:
                self.registry.record_announce(peer)
                found.append(peer)
        return found

    # -- mutual authentication -------------------------------------
    def handshake(self, peer_public_key_hex):
        """Mutual nonce challenge over the relay. Both sides prove
        identity before any session — and before any IP exists in
        the conversation at all. Returns True on mutual auth."""
        if self.rate.blocked(peer_public_key_hex):
            self._log("router_auth_rate_limited",
                      {"peer": peer_public_key_hex[:12]})
            return False
        if self.registry.state_of(peer_public_key_hex) != "allow":
            self._log("router_auth_refused",
                      {"peer": peer_public_key_hex[:12],
                       "state": self.registry.state_of(
                           peer_public_key_hex)})
            return False
        peer_node = identity_mod.node_id_for_public_key(
            bytes.fromhex(peer_public_key_hex))
        # I challenge the peer; peer challenges me. In the relay
        # contract both challenges travel as mailbox messages; the
        # in-process path exchanges them directly for tests.
        my_challenge = make_challenge(self.identity,
                                      peer_public_key_hex,
                                      now=int(self.clock()))
        self.transport.send(peer_node, {
            "kind": "challenge", "challenge": my_challenge})
        self._pending = getattr(self, "_pending", {})
        self._pending[my_challenge["nonce"]] = my_challenge
        return my_challenge  # peer answers via poll()/answer()

    def answer_challenge(self, challenge):
        """Answer a peer's challenge if the peer is allowlisted.
        Validates schema/recipient/sender binding/nonce and rate
        limit first — never an unthrottled signing oracle (Neon)."""
        if not isinstance(challenge, dict) \
                or challenge.get("schema") != CHALLENGE_SCHEMA \
                or challenge.get("to_node") != self.identity.node_id \
                or not _valid_nonce(challenge.get("nonce")):
            self._log("router_challenge_dropped",
                      {"reason": "bad challenge shape"})
            return None
        peer_pub = challenge.get("from_public_key", "")
        if not isinstance(peer_pub, str):
            return None
        peer_pub = peer_pub.lower()
        try:
            if identity_mod.node_id_for_public_key(
                    bytes.fromhex(peer_pub)) != challenge.get("from_node"):
                self._log("router_challenge_dropped",
                          {"reason": "from_node/key mismatch"})
                return None
        except (ValueError, TypeError):
            return None
        if self.rate.blocked(peer_pub):
            return None
        now_s = int(self.clock())
        self._seen_nonces = {n: e for n, e in
                             self._seen_nonces.items() if e > now_s}
        if challenge["nonce"] in self._seen_nonces:
            self._log("router_challenge_dropped",
                      {"reason": "nonce replay"})
            return None
        if len(self._pending) >= 64:
            return None
        self._seen_nonces[challenge["nonce"]] = now_s + 3600
        try:
            issued_at = int(challenge.get("issued_at", 0))
        except (TypeError, ValueError):
            issued_at = 0
        now = int(self.clock())
        if now - issued_at > 3600 or issued_at - now > 300:
            self._log("router_challenge_dropped",
                      {"reason": "stale/future challenge"})
            return None  # replayed challenge: silent drop
        if self.registry.state_of(peer_pub) != "allow":
            self._log("router_challenge_dropped",
                      {"peer": peer_pub[:12]})
            return None  # silent drop
        response = respond_challenge(self.identity, challenge)
        self.transport.send(challenge["from_node"], {
            "kind": "challenge_response", "response": response})
        # Mutual: challenge them back so I verify them too.
        back = make_challenge(self.identity, peer_pub,
                              now=int(self.clock()))
        self.transport.send(challenge["from_node"], {
            "kind": "challenge", "challenge": back})
        self._pending = getattr(self, "_pending", {})
        self._pending[back["nonce"]] = back
        return response

    def complete_handshake(self, challenge, response, _via_poll=False):
        """Verify the peer's response; establish the session."""
        peer_pub = response.get("public_key", "") \
            if isinstance(response, dict) else ""
        if not isinstance(peer_pub, str):
            peer_pub = ""
        peer_pub = peer_pub.lower()
        if self.rate.blocked(peer_pub):
            return False
        if self.registry.state_of(peer_pub) != "allow" \
                or not verify_response(challenge, response):
            # Blame only a key that at least binds to its node id;
            # unverified spoofs must not lock out the real peer.
            try:
                bound = identity_mod.node_id_for_public_key(
                    bytes.fromhex(peer_pub)) == response.get("node_id")
            except (ValueError, TypeError, AttributeError):
                bound = False
            if bound and not _via_poll:
                # Direct caller presenting its own bad response is
                # rate-limited; relay spoofs (_via_poll) never blame
                # the claimed key — poll bounds attempts per nonce.
                self.rate.record_failure(peer_pub)
            self._log("router_auth_failed", {"peer": peer_pub[:12]})
            return False
        self.sessions[peer_pub] = {
            "node_id": response["node_id"], "since": int(self.clock())}
        self._log("router_authenticated",
                  {"peer": response["node_id"]})
        return True

    def authenticated(self, peer_public_key_hex):
        if not isinstance(peer_public_key_hex, str):
            return False
        sess = self.sessions.get(peer_public_key_hex.lower())
        if not sess:
            return False
        if int(self.clock()) - sess.get("since", 0) > 3600:
            self.sessions.pop(peer_public_key_hex.lower(), None)
            return False
        if self.registry.state_of(peer_public_key_hex) != "allow":
            self.sessions.pop(peer_public_key_hex.lower(), None)
            return False  # revoke clears session
        return True

    # -- relay envelope send/poll ----------------------------------
    def send_envelope(self, peer_public_key_hex, envelope,
                      encrypt=True):
        """Relay-only send. Offline: persisted outbox + backoff."""
        peer_node = identity_mod.node_id_for_public_key(
            bytes.fromhex(peer_public_key_hex))
        if encrypt:
            sealed = encrypt_payload(
                peer_public_key_hex,
                json.dumps(envelope).encode())
            message = {"kind": "envelope_sealed",
                       "from_node": self.identity.node_id,
                       "from_public_key":
                           self.identity.public_key.hex(),
                       "sealed": sealed}
        else:
            message = {"kind": "envelope",
                       "from_node": self.identity.node_id,
                       "from_public_key":
                           self.identity.public_key.hex(),
                       "envelope": envelope}
        try:
            self.transport.send(peer_node, message)
            return {"status": "relayed", "to_node": peer_node,
                    "encrypted": encrypt}
        except RouterRefused:
            entry = {
                "to_node": peer_node, "message": message,
                "attempts": 0, "next_try": int(self.clock())}
            entry["signature"] = self.identity.sign(_canonical(entry))
            self._outbox.append(entry)
            self._save_outbox()
            return {"status": "offline-queued", "to_node": peer_node,
                    "encrypted": encrypt}

    def _save_outbox(self):
        if self.outbox_path:
            self.outbox_path.parent.mkdir(parents=True, exist_ok=True)
            # Atomic replace: a kill mid-save leaves either the old
            # or the new outbox, never a truncated one (0.11.6).
            tmp = self.outbox_path.with_suffix(
                self.outbox_path.suffix + ".tmp")
            tmp.write_text(
                "\n".join(json.dumps(e) for e in self._outbox)
                + ("\n" if self._outbox else ""), "utf-8")
            tmp.replace(self.outbox_path)

    def _outbox_entry_valid(self, entry):
        """Re-verify a persisted outbox entry before flush (Grok
        review): local file write must not inject relay traffic.
        Entry must carry this node's signature over its contents,
        sender fields must match this identity, kind allowlisted."""
        try:
            if not isinstance(entry, dict):
                return False
            message = entry.get("message") or {}
            if message.get("kind") not in ("envelope",
                                            "envelope_sealed"):
                return False
            if message.get("from_node") != self.identity.node_id:
                return False
            if message.get("from_public_key") != \
                    self.identity.public_key.hex():
                return False
            return identity_mod.verify(
                self.identity.public_key.hex(),
                _canonical(_unsigned(entry)),
                entry.get("signature", ""))
        except Exception:
            return False

    def flush_outbox(self, now=None):
        """Retry offline queue with exponential backoff. Poisoned
        or unsigned entries are dropped + audited, never sent."""
        now = int(self.clock()) if now is None else now
        sent, remaining = 0, []
        for entry in self._outbox:
            if not self._outbox_entry_valid(entry):
                self._log("router_outbox_dropped",
                          {"reason": "signature/sender check failed"})
                continue
            if entry["next_try"] > now:
                remaining.append(entry)
                continue
            try:
                self.transport.send(entry["to_node"], entry["message"])
                sent += 1
            except RouterRefused:
                entry["attempts"] += 1
                if entry["attempts"] > 20:
                    self._log("router_outbox_dropped",
                              {"reason": "retry cap"})
                    continue
                entry["next_try"] = now + min(3600, 30 * 2 ** entry["attempts"])
                entry["signature"] = self.identity.sign(
                    _canonical(_unsigned(entry)))
                remaining.append(entry)
        self._outbox = remaining
        self._save_outbox()
        return {"sent": sent, "remaining": len(remaining)}

    def poll(self):
        """Fetch relay mailbox. Verified envelopes from allowed
        peers with jobs service; deny/mute/tamper/replay dropped +
        audited. Per-message isolation: one malformed item never
        loses the rest of the batch (Neon audit)."""
        accepted = []
        for message in self.transport.poll(self.identity.node_id):
            try:
                item = self._poll_one(message)
            except Exception:
                self._log("router_drop",
                          {"reason": "malformed mailbox message"})
                continue
            if item is not None:
                accepted.append(item)
        return accepted

    def _poll_one(self, message):
        if not isinstance(message, dict):
            return None
        kind = message.get("kind")
        if kind == "challenge":
            self.answer_challenge(message.get("challenge"))
            return None
        if kind == "challenge_response":
            response = message.get("response")
            if not isinstance(response, dict):
                return None
            # Peek, verify, THEN pop: a spoofed response must not
            # destroy a real pending challenge (Neon lockout DoS).
            challenge = self._pending.get(response.get("nonce"))
            if challenge:
                attempts = getattr(self, "_pending_attempts", {})
                self._pending_attempts = attempts
                attempts[response["nonce"]] = \
                    attempts.get(response["nonce"], 0) + 1
                if self.complete_handshake(
                        challenge, response, _via_poll=True):
                    self._pending.pop(response.get("nonce"), None)
                    attempts.pop(response["nonce"], None)
                elif attempts[response["nonce"]] >= 5:
                    self._pending.pop(response.get("nonce"), None)
                    attempts.pop(response["nonce"], None)
            return None
        if kind == "direct":
            body = self._receive_direct(message)
            return {"kind": "direct", "direct": body} if body else None
        envelope = None
        if kind == "envelope_sealed":
            try:
                envelope = json.loads(decrypt_payload(
                    self.identity, message["sealed"]).decode())
            except Exception:
                self._log("router_drop", {"reason": "decrypt failed"})
                return None
        elif kind == "envelope":
            envelope = message.get("envelope")
        else:
            return None
        if not isinstance(envelope, dict):
            return None
        proposer_pub = envelope.get("proposer_public_key", "")
        if not isinstance(proposer_pub, str):
            return None
        proposer_pub = proposer_pub.lower()
        sender_pub = message.get("from_public_key")
        if not isinstance(sender_pub, str) \
                or sender_pub.lower() != proposer_pub:
            self._log("router_drop",
                      {"reason": "sender/proposer mismatch"})
            return None
        if self.rate.blocked(proposer_pub):
            return None
        state = self.registry.state_of(proposer_pub)
        if state != "allow":
            self._log("router_drop",
                      {"reason": f"peer state {state}",
                       "peer": proposer_pub[:12]})
            return None
        if not self.registry.service_allowed(proposer_pub, "jobs"):
            self._log("router_drop",
                      {"reason": "jobs service not permitted",
                       "peer": proposer_pub[:12]})
            return None
        ok, problems = envelope_mod.verify_envelope(
            envelope, now=int(self.clock()))
        if not ok:
            # Do NOT blame proposer_pub: it is attacker-supplied
            # until the signature verifies (third-party lockout).
            self._log("router_drop",
                      {"reason": "envelope invalid: "
                                 + "; ".join(problems)})
            return None
        if envelope["envelope_hash"] in self._seen:
            self._log("router_drop", {"reason": "replay",
                                      "hash": envelope[
                                          "envelope_hash"][:12]})
            return None
        if len(self._seen) > 8192:
            self._seen.clear()
        self._seen.add(envelope["envelope_hash"])
        return {"kind": "envelope", "envelope": envelope}

    # -- optional direct mode --------------------------------------
    def request_direct(self, peer_public_key_hex, my_ip, my_port):
        """Share my IP ONLY after mutual auth + per-node direct
        approval, inside a signed + recipient-encrypted payload."""
        if not self.authenticated(peer_public_key_hex):
            raise RouterRefused(
                "direct refused: mutual authentication first")
        if not self.registry.direct_allowed(peer_public_key_hex):
            raise RouterRefused(
                "direct refused: peer not approved for direct mode")
        import ipaddress
        try:
            ipaddress.ip_address(my_ip)
            my_port = int(my_port)
            if not 1 <= my_port <= 65535:
                raise ValueError
        except (ValueError, TypeError):
            raise RouterRefused("direct refused: bad ip/port") from None
        body = {
            "schema": DIRECT_SCHEMA,
            "from_node": self.identity.node_id,
            "to_node": identity_mod.node_id_for_public_key(
                bytes.fromhex(peer_public_key_hex)),
            "ip": my_ip, "port": int(my_port),
            "issued_at": int(self.clock()),
            "nonce": secrets.token_hex(16),
        }
        body["signature"] = self.identity.sign(_canonical(body))
        sealed = encrypt_payload(peer_public_key_hex,
                                 json.dumps(body).encode())
        peer_node = body["to_node"]
        self.transport.send(peer_node, {
            "kind": "direct",
            "from_node": self.identity.node_id,
            "from_public_key": self.identity.public_key.hex(),
            "sealed": sealed})
        self._log("router_direct_offered", {"peer": peer_node})
        return {"status": "direct-offered", "to_node": peer_node}

    def _receive_direct(self, message):
        peer_pub = message.get("from_public_key", "")
        if not isinstance(peer_pub, str):
            return None
        peer_pub = peer_pub.lower()
        # Receiver side of auth-before-IP (0.11.11): a signed direct
        # offer is still refused until mutual auth completed in
        # this session — approval alone never surfaces an IP.
        if not self.authenticated(peer_pub):
            self._log("router_direct_dropped",
                      {"reason": "no authenticated session",
                       "peer": peer_pub[:12]})
            return None
        if not self.registry.direct_allowed(peer_pub):
            self._log("router_direct_dropped",
                      {"peer": peer_pub[:12]})
            return None
        try:
            body = json.loads(decrypt_payload(
                self.identity, message["sealed"]).decode())
        except Exception:
            return None
        now_s = int(self.clock())
        try:
            issued_at = int(body.get("issued_at", 0))
        except (TypeError, ValueError):
            issued_at = 0
        if body.get("schema") != DIRECT_SCHEMA \
                or body.get("to_node") != self.identity.node_id \
                or body.get("from_node") != message.get("from_node") \
                or not _valid_nonce(body.get("nonce")) \
                or now_s - issued_at > 300 or issued_at - now_s > 300 \
                or body.get("nonce") in self._seen_nonces \
                or not identity_mod.verify(
                    peer_pub, _canonical(_unsigned(body)),
                    body.get("signature", "")):
            self._log("router_direct_dropped",
                      {"reason": "bad/stale/replayed direct handshake"})
            return None
        self._seen_nonces[body["nonce"]] = now_s + 3600
        return body
