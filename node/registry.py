"""Machine registry: one signed entry per machine in the node system.

Each machine registers itself with its own identity key, so an entry is
bound to its node id by signature — a machine cannot impersonate
another machine's terminal or capabilities. The registry travels with
the repo transport (machines.json at the repo root).
"""

import json
import time
from pathlib import Path

from . import identity as identity_mod
from .envelope import canonical

ROLES = ("laptop-desktop", "mya-box", "future")
THEMES = ("sun", "dec")
CAPABILITIES = ("render", "kaggle", "cloud:amd", "cloud:openrouter",
                "cloud:nvidia", "tts", "research", "schedule", "approve")


def make_entry(identity, display_name, role, capabilities, theme="sun",
               status="online", now=None):
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {THEMES}")
    unknown = set(capabilities) - set(CAPABILITIES)
    if unknown:
        raise ValueError(f"unknown capabilities: {sorted(unknown)}")
    now = int(time.time() if now is None else now)
    entry = {
        "node_id": identity.node_id,
        "public_key": identity.public_key.hex(),
        "fingerprint": identity.fingerprint,
        "display_name": display_name,
        "role": role,
        "capabilities": sorted(capabilities),
        "terminal_theme": theme,
        "status": status,
        "registered_at": now,
        "last_seen": now,
    }
    entry["signature"] = identity.sign(canonical(entry))
    return entry


def verify_entry(entry):
    reasons = []
    if not isinstance(entry, dict):
        return False, ["entry is not an object"]
    if entry.get("role") not in ROLES:
        reasons.append("bad role")
    if entry.get("terminal_theme") not in THEMES:
        reasons.append("bad terminal theme")
    if set(entry.get("capabilities") or []) - set(CAPABILITIES):
        reasons.append("unknown capability")
    pub = entry.get("public_key", "")
    try:
        pub_bytes = bytes.fromhex(pub)
        if identity_mod.node_id_for_public_key(pub_bytes) != entry.get("node_id"):
            reasons.append("node id does not match public key")
        if identity_mod.fingerprint_for_public_key(pub_bytes) != entry.get("fingerprint"):
            reasons.append("fingerprint does not match public key")
    except (ValueError, TypeError):
        reasons.append("bad public key")
    unsigned = {k: v for k, v in entry.items() if k != "signature"}
    if not identity_mod.verify(pub, canonical(unsigned), entry.get("signature", "")):
        reasons.append("bad entry signature")
    return not reasons, reasons


class Registry:
    def __init__(self, path):
        self.path = Path(path)

    def entries(self):
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text("utf-8"))
        return data.get("machines", [])

    def upsert(self, entry):
        """Add or refresh a machine. Refuses unsigned entries and any
        attempt to rebind an existing node id to a different key."""
        ok, problems = verify_entry(entry)
        if not ok:
            raise ValueError("registry entry invalid: " + "; ".join(problems))
        entries = self.entries()
        for existing in entries:
            if existing["node_id"] == entry["node_id"] and \
                    existing["public_key"] != entry["public_key"]:
                raise ValueError(
                    "node id already registered to a different key; "
                    "refusing impersonation")
        entries = [e for e in entries if e["node_id"] != entry["node_id"]]
        entries.append(entry)
        entries.sort(key=lambda e: e["node_id"])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"machines": entries}, indent=2, sort_keys=True) + "\n",
            "utf-8")
        return entry

    def verified_entries(self):
        return [e for e in self.entries() if verify_entry(e)[0]]
