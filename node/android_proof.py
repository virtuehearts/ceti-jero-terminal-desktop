"""Android lite 3B/TTS proof measurement validation (0.11.1).

The native proof itself runs on Jero's Pixel (APK + llama.cpp
Android, not built here). This module defines the measurement
record the proof must produce and refuses dishonest records:
hash mismatch, invented numbers, silent cloud fallback, or a
"usable" claim without measured tok/s + RAM.
"""
import hashlib, json
from pathlib import Path

REQUIRED = ("model", "sha256", "tok_per_sec", "peak_ram_mb",
            "ttft_ms", "thermal", "tts", "envelope_signed",
            "offline_queued")

def validate_measurement(record, manifest=None):
    problems = []
    if not isinstance(record, dict):
        return False, ["record must be an object"]
    for field in REQUIRED:
        if field not in record:
            problems.append(f"missing {field}")
    if problems:
        return False, problems
    sha = str(record["sha256"])
    if len(sha) != 64 or any(c not in "0123456789abcdef"
                              for c in sha.lower()):
        problems.append("sha256 must be 64 hex chars")
    if manifest is not None:
        pin = (manifest.get("model") or {})
        if pin.get("status") != "pinned":
            problems.append("model pin is pending; proof cannot "
                            "claim a pinned model yet")
        elif pin.get("sha256") != sha:
            problems.append("sha256 does not match release pin; "
                            "refuse to load")
    for field in ("tok_per_sec", "peak_ram_mb", "ttft_ms"):
        value = record[field]
        if not isinstance(value, (int, float)) or value < 0:
            problems.append(f"{field} must be a measured number >= 0")
    if record["tts"] not in ("android-tts", "pocket", "failed",
                              "unavailable"):
        problems.append("tts must name the real engine or failure")
    if record.get("fixture"):
        problems.append("fixture record is not a device proof")
    if record.get("cloud_fallback"):
        problems.append("silent cloud fallback is forbidden")
    if record.get("usable_claim") and not (
            record["tok_per_sec"] > 0 and record["peak_ram_mb"] > 0):
        problems.append("usable claim needs measured tok/s and RAM")
    return not problems, problems

def verify_model_file(path, manifest):
    """Size + SHA-256 check before any inference. Refuses when the
    pin is pending or the file does not match exactly."""
    pin = (manifest or {}).get("model") or {}
    if pin.get("status") != "pinned":
        raise ValueError("model pin pending; refusing to load "
                         "an unpinned GGUF")
    data_path = Path(path)
    size = data_path.stat().st_size
    if pin.get("bytes") is not None and size != pin["bytes"]:
        raise ValueError(f"model size {size} != pinned "
                         f"{pin['bytes']}; refuse to load")
    digest = hashlib.sha256()
    with data_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != pin.get("sha256"):
        raise ValueError("model sha256 mismatch; refuse to load")
    return {"bytes": size, "sha256": digest.hexdigest(),
            "model": pin.get("name", "")}

def load_manifest(path):
    return json.loads(Path(path).read_text("utf8"))

# --- Grok build round (0.11.7): measurement harness helpers --------
# Fixture records are labelled fixture=True and can never validate
# as a real proof or carry a usable claim.

def fixture_record():
    return {"fixture": True, "model": "fixture-3b-heretic",
            "sha256": "0" * 64, "tok_per_sec": 0, "peak_ram_mb": 0,
            "ttft_ms": 0, "thermal": "fixture", "tts": "unavailable",
            "envelope_signed": False, "offline_queued": False,
            "usable_claim": False}


def parse_thermal_log(text):
    """'t_s,temp_c,ram_mb' CSV lines -> summary; bad lines counted,
    never invented. Header line tolerated."""
    rows, bad = [], 0
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.lower().startswith("t_s"):
            continue
        parts = [p.strip() for p in line.split(",")]
        try:
            rows.append((float(parts[0]), float(parts[1]),
                         float(parts[2])))
        except (ValueError, IndexError):
            bad += 1
    if not rows:
        return {"samples": 0, "bad_lines": bad, "peak_temp_c": None,
                "peak_ram_mb": None, "duration_s": 0}
    return {"samples": len(rows), "bad_lines": bad,
            "peak_temp_c": max(r[1] for r in rows),
            "peak_ram_mb": max(r[2] for r in rows),
            "duration_s": max(r[0] for r in rows)
            - min(r[0] for r in rows)}


def check_offline_queue(entries):
    """Offline queue fixture check: entries must be signed-envelope
    shaped dicts with unique nonces; unsigned entries are refused,
    duplicates flagged (replay)."""
    problems, seen = [], set()
    for i, entry in enumerate(entries or []):
        if not isinstance(entry, dict) or not entry.get("signature"):
            problems.append(f"entry {i} unsigned")
            continue
        nonce = entry.get("nonce")
        if not nonce:
            problems.append(f"entry {i} missing nonce")
        elif nonce in seen:
            problems.append(f"entry {i} duplicate nonce (replay)")
        seen.add(nonce)
    return {"ok": not problems, "count": len(entries or []),
            "problems": problems}


# --- Grok build 6 (0.11.20): offline submit-once + TTS honesty ---

def load_manifest_strict(path):
    """Missing pin file fails closed — never an unpinned load."""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"model pin file missing: {p}; refusing "
                         "to load an unpinned GGUF")
    return load_manifest(p)


def tts_measurement(audio_bytes):
    """TTS counts as measured only with real audio bytes."""
    if isinstance(audio_bytes, (bytes, bytearray)) and len(audio_bytes) > 44:
        return {"tts_measured": True, "bytes": len(audio_bytes)}
    return {"tts_measured": False, "state": "not measured"}


class OfflineQueue:
    """Signed proposals queued offline; submitted once on reconnect.
    Duplicate nonce submission is refused (replay)."""

    def __init__(self):
        self._pending = []
        self._submitted_nonces = set()

    def enqueue(self, entry):
        check = check_offline_queue([entry])
        if not check["ok"]:
            return {"state": "refused", "problems": check["problems"]}
        if entry["nonce"] in self._submitted_nonces or any(
                e["nonce"] == entry["nonce"] for e in self._pending):
            return {"state": "refused",
                    "problems": ["duplicate nonce (replay)"]}
        stored = dict(entry, offline=True)
        self._pending.append(stored)
        return {"state": "queued-offline", "count": len(self._pending)}

    def reconnect_submit(self, submit_fn):
        submitted, refused = [], []
        pending, self._pending = self._pending, []
        for entry in pending:
            if entry["nonce"] in self._submitted_nonces:
                refused.append(entry["nonce"])
                continue
            submit_fn(entry)
            self._submitted_nonces.add(entry["nonce"])
            submitted.append(entry["nonce"])
        return {"submitted": submitted, "refused": refused,
                "remaining": len(self._pending)}
