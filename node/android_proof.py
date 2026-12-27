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
