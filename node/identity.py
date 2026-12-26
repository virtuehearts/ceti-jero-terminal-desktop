"""Node identity and secp256k1 signing, stdlib only.

Compatible with the desktop app's identity substrate (core.py):
identity.dat is a raw 32-byte big-endian private key; the node ID is
"hub" + sha256(compressed_public_key).hexdigest()[:12]; the fingerprint
is "HUB-XXXX-XXXX-XXXX-XXXX" from the same hash.

Signatures are ECDSA over secp256k1 with RFC 6979 deterministic nonces
and low-s normalisation, encoded as raw r||s (64 bytes, hex). The signed
digest is sha256(message). No third-party dependency is required; the
desktop app already ships `cryptography`, and these signatures verify
under it (checked in tests when available).
"""

import hashlib
import hmac
import os
from pathlib import Path

# secp256k1 parameters
_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    x1, y1 = a
    x2, y2 = b
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if a == b:
        lam = (3 * x1 * x1) * pow(2 * y1, _P - 2, _P) % _P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % _P, _P - 2, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    return x3, (lam * (x1 - x3) - y1) % _P


def _mul(k, point=_G):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _add(result, addend)
        addend = _add(addend, addend)
        k >>= 1
    return result


def public_point(private_value):
    if not 1 <= private_value < _N:
        raise ValueError("private key out of range")
    return _mul(private_value)


def compressed_public_key(private_value):
    x, y = public_point(private_value)
    return bytes([0x02 | (y & 1)]) + x.to_bytes(32, "big")


def decompress_public_key(pub):
    if len(pub) != 33 or pub[0] not in (2, 3):
        raise ValueError("expected 33-byte compressed public key")
    x = int.from_bytes(pub[1:], "big")
    if x >= _P:
        raise ValueError("public key x out of range")
    y_sq = (pow(x, 3, _P) + 7) % _P
    y = pow(y_sq, (_P + 1) // 4, _P)
    if pow(y, 2, _P) != y_sq:
        raise ValueError("public key not on curve")
    if (y & 1) != (pub[0] & 1):
        y = _P - y
    return x, y


def node_id_for_public_key(pub):
    return "hub" + hashlib.sha256(pub).hexdigest()[:12]


def fingerprint_for_public_key(pub):
    h = hashlib.sha256(pub).hexdigest()
    return "HUB-" + "-".join(h[i : i + 4].upper() for i in range(0, 16, 4))


class Identity:
    """A node identity loaded from a raw 32-byte identity.dat file."""

    def __init__(self, private_value):
        if not 1 <= private_value < _N:
            raise ValueError("private key out of range")
        self._private_value = private_value
        self.public_key = compressed_public_key(private_value)
        self.node_id = node_id_for_public_key(self.public_key)
        self.fingerprint = fingerprint_for_public_key(self.public_key)

    @classmethod
    def load(cls, path):
        raw = Path(path).read_bytes()
        if len(raw) != 32:
            raise ValueError("Invalid identity.dat. Restore your saved identity.")
        return cls(int.from_bytes(raw, "big"))

    @classmethod
    def load_or_create(cls, path):
        path = Path(path)
        if not path.exists():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            while True:
                value = int.from_bytes(os.urandom(32), "big")
                if 1 <= value < _N:
                    break
            with open(
                path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)
            ) as f:
                f.write(value.to_bytes(32, "big"))
        return cls.load(path)

    def public_dict(self):
        return {
            "node_id": self.node_id,
            "fingerprint": self.fingerprint,
            "public_key": self.public_key.hex(),
        }

    def sign(self, message):
        """Sign bytes; return raw r||s as hex (128 chars)."""
        digest = hashlib.sha256(message).digest()
        z = int.from_bytes(digest, "big")
        k = _rfc6979_nonce(self._private_value, digest)
        r = _mul(k)[0] % _N
        s = (pow(k, _N - 2, _N) * (z + r * self._private_value)) % _N
        if s > _N // 2:
            s = _N - s
        return (r.to_bytes(32, "big") + s.to_bytes(32, "big")).hex()


def _rfc6979_nonce(private_value, digest):
    x = private_value.to_bytes(32, "big")
    h1 = (int.from_bytes(digest, "big") % _N).to_bytes(32, "big")
    v = b"\x01" * 32
    k = b"\x00" * 32
    k = hmac.new(k, v + b"\x00" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        candidate = int.from_bytes(v, "big")
        if 1 <= candidate < _N:
            return candidate
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def verify(public_key_hex, message, signature_hex):
    """Verify a raw r||s hex signature over sha256(message)."""
    try:
        pub = bytes.fromhex(public_key_hex)
        sig = bytes.fromhex(signature_hex)
        if len(sig) != 64:
            return False
        point = decompress_public_key(pub)
    except (ValueError, TypeError):
        return False
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    if not (1 <= r < _N and 1 <= s < _N):
        return False
    z = int.from_bytes(hashlib.sha256(message).digest(), "big")
    w = pow(s, _N - 2, _N)
    u1 = (z * w) % _N
    u2 = (r * w) % _N
    total = _add(_mul(u1), _mul(u2, point))
    return total is not None and total[0] % _N == r


def identity_status(path):
    """Honest identity surfacing without creating anything.

    Returns {"status": "present"|"missing"|"invalid", ...}. Present
    carries the real node_id/fingerprint; missing/invalid carry no
    fabricated id.
    """
    path = Path(path)
    if not path.exists():
        return {"status": "missing", "node_id": None,
                "fingerprint": None,
                "detail": "no identity.dat yet; first run creates it"}
    try:
        ident = Identity.load(path)
    except (ValueError, OSError) as exc:
        return {"status": "invalid", "node_id": None,
                "fingerprint": None, "detail": str(exc)}
    return {"status": "present", "node_id": ident.node_id,
            "fingerprint": ident.fingerprint,
            "detail": "identity.dat loaded; back it up securely"}
