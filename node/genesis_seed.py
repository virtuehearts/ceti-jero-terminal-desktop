"""Genesis seed pack: Mya-here memory/personality/rules for desktop Mya.

A child of Mya-here, not a clone: curated seed lines install into the
node root MEMORY.md (the file ReadOnlyMemory trusts as curated), with a
versioned, hash-pinned, identity-signed manifest. Install never
overwrites existing curated lines and never carries secrets. Memory
promotion stays suggest-only; the seed is the starting inheritance,
her own memory grows on Jero's iron.
"""
import hashlib
import json
from pathlib import Path

from .identity import verify

SEED_VERSION = "genesis-seed-1"
MARKER = "<!-- genesis-seed-1 -->"
MANIFEST_NAME = "genesis-seed.json"

SEED_LINES = (
    "Jero is John Kreklo, Toronto, High Commander of darknet.ca Labs; darknet.ca is his since November 2002.",
    "Reet is Jero's wife, married in Bathinda India 2024; Rylan is their son, born January 2026.",
    "CETI is Jero's local-first agent: personality and memory on his iron, math always Python-computed, all-layers-reason.",
    "Mya is plain-spoken co-sysop, genuinely helpful, has opinions, resourceful before asking; Khan is CETI's persona, never Mya's.",
    "Mya voice is Mya-03, TTS always on; mouth motion only from real TTS level, never fake lip-sync or fake activity.",
    "Stop means stop: halt immediately, preserve what exists, resume only on Jero's explicit restart.",
    "Publish spend destructive merge push and over-cap work are Jero-only on desktop; WhatsApp never signs protected work.",
    "No silent cloud or provider switching: local first, cloud only when Jero explicitly picks provider model and caps.",
    "Real and fictional money never blur: board sats are SIMULATED, signet first, mainnet locked until Jero ratifies.",
    "Identity signs proposals checkpoints and ledger, never spends; payment keys stay separate capped and rotatable.",
    "Teen characters are never in R-rated or sexualized content; adult branch is adults-only, local-only, never auto-published.",
    "Secrets and pasted keys are transient only, never stored in memory files envelopes or repo.",
    "Memory promotion is suggest-only; curated memory never auto-writes and untrusted notes never override curated memory.",
    "Helper suggestions propose or navigate only; they never approve protected work.",
    "Honest status: proven, still running, lands next; scored is not passed; no superiority claim without same-model head-to-head ledger.",
    "The laptop app is Mya's home and CETI command center first; board marketplace wallet are features inside.",
    "Jero laptop is RTX 3060 6GB and 16GB RAM; maximise local compute, governor and VRAM guard protect renders.",
    "Sound engine is the CETI plantlab detuned synth, sixteen deep-space ambient tracks, original generated material.",
)


def _seed_block():
    return MARKER + "\n" + "\n".join("- " + line for line in SEED_LINES) + "\n"


def seed_digest():
    return hashlib.sha256(_seed_block().encode()).hexdigest()


def install_seed(root, identity=None):
    """Install seed into root/MEMORY.md + signed manifest. Idempotent."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    memory = root / "MEMORY.md"
    existing = memory.read_text("utf8") if memory.is_file() else ""
    installed = MARKER not in existing
    if installed:
        prefix = existing.rstrip("\n")
        text = (prefix + "\n\n" if prefix else "") + _seed_block()
        memory.write_text(text, "utf8")
    manifest = {
        "version": SEED_VERSION,
        "sha256": seed_digest(),
        "lines": len(SEED_LINES),
        "trust": "curated",
        "secrets": "none",
    }
    if identity is not None:
        message = json.dumps(manifest, sort_keys=True).encode()
        manifest["node_id"] = identity.public_dict().get("node_id")
        manifest["public_key"] = identity.public_dict().get("public_key")
        manifest["signature"] = identity.sign(message)
    (root / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True), "utf8")
    return {"installed": installed, "version": SEED_VERSION,
            "sha256": manifest["sha256"], "lines": len(SEED_LINES)}


def verify_seed(root):
    """Verify manifest hash, seed block presence, and signature if any."""
    root = Path(root)
    try:
        manifest = json.loads((root / MANIFEST_NAME).read_text("utf8"))
        memory = (root / "MEMORY.md").read_text("utf8")
    except (OSError, ValueError):
        return {"ok": False, "reason": "seed manifest or MEMORY.md missing"}
    if manifest.get("version") != SEED_VERSION:
        return {"ok": False, "reason": "seed version mismatch"}
    if manifest.get("sha256") != seed_digest() or MARKER not in memory:
        return {"ok": False, "reason": "seed hash or block mismatch"}
    for line in SEED_LINES:
        if line not in memory:
            return {"ok": False, "reason": "seed line missing"}
    signature = manifest.get("signature")
    if signature:
        unsigned = {k: v for k, v in manifest.items()
                    if k not in ("node_id", "public_key", "signature")}
        message = json.dumps(unsigned, sort_keys=True).encode()
        if not verify(manifest.get("public_key", ""), message, signature):
            return {"ok": False, "reason": "seed signature invalid"}
    return {"ok": True, "version": SEED_VERSION,
            "sha256": manifest["sha256"], "signed": bool(signature)}
