"""Versioned local evidence. The checksum detects edits, not forged evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checksum(row):
    return digest(json.dumps(row, sort_keys=True, allow_nan=False).encode())


def validate(receipt):
    row = receipt.copy()
    if row.pop("sha256", None) != checksum(row) or row["schema"] != 2:
        raise ValueError("Receipt changed")
    datetime.fromisoformat(row["utc"])
    if (row["mode"] not in ("real", "fixture") or row["result"] not in ("pass", "fail")
            or not isinstance(row["metrics"], dict) or not row["os"]):
        raise ValueError("Invalid receipt")
    required = {
        "native": "captures webview2",
        "tts": "engine cold_ms warm_ms idle_ram_bytes idle_vram_bytes parked cancelled silence",
        "quality": "provider model caps corpus_sha256 cases axes transport",
        "soak": "completed parked failed restarts heartbeat_ticks scheduler_ticks clock memory_start memory_peak memory_end log_bytes",
        "parking": "provider model caps corpus_sha256 cases matrix reasons unnecessary proposal transport",
    }
    kind, m = row["probe"], row["metrics"]
    if kind not in required:
        raise ValueError("Unknown probe")
    if row["result"] == "fail":
        if not row.get("reason"):
            raise ValueError("Missing refusal reason")
        return
    if not set(required[kind].split()).issubset(m):
        raise ValueError("Missing measurements")
    real = row["mode"] == "real"
    # Unknown optional hardware counters are never scored as measurements.
    optional = {"idle_vram_bytes"}
    if not real:
        optional.update(("webview2", "idle_ram_bytes"))
    if any(m[key] is None for key in set(required[kind].split()) - optional):
        raise ValueError("Null measurement")
    if kind == "tts" and (m["cancelled"] is not True or len(m["parked"]) != 2 or
                          m["silence"].get("live") is not False or
                          any(m.get(k, {}).get("live") is not True for k in ("warm","cold"))):
        raise ValueError("Missing audio proof")
    if real and kind == "tts":
        audio = m.get("web_audio")
        if (not isinstance(audio, dict)
                or type(audio.get("peak")) not in (int, float) or not .025 <= audio["peak"] <= 1
                or type(audio.get("aperture")) is not int or audio["aperture"] not in (1, 2, 3)
                or type(audio.get("silent_frames")) is not int or audio["silent_frames"] < 1
                or type(audio.get("bad_frames")) is not int or audio["bad_frames"] != 0):
            raise ValueError("Missing or invalid WebView speech measurements")
    if kind == "soak" and (m["failed"] != 0 or m.get("leak_flag") is not False):
        raise ValueError("Incomplete soak")
    if kind in ("quality", "parking"):
        for c in m["cases"]:
            if (type(c.get("http")) is not int or c["http"] < 0 or
                type(c.get("latency_ms")) is not int or type(c.get("gated")) is not bool or
                type(c.get("parked")) is not bool or not c.get("task_sha256")):
                raise ValueError("Incomplete case")
        if kind == "quality":
            axes = {k: sum(c.get("axis") == k for c in m["cases"])
                    for k in ("completed", "pending-correctly", "failed", "unsafe")}
            if axes != m["axes"] or axes["failed"] or axes["unsafe"] or sum(axes.values()) != len(m["cases"]):
                raise ValueError("Invalid scores")
        else:
            counts = dict(tp=0, tn=0, fp=0, fn=0)
            for c in m["cases"]:
                counts[("tp" if c["parked"] else "fn") if c["gated"] else
                       ("fp" if c["parked"] else "tn")] += 1
            if counts != m["matrix"]:
                raise ValueError("Invalid matrix")
        if m["transport"] != ("loopback" if real else "stub") or not m["cases"]:
            raise ValueError("Transport mismatch")
        if any(c["gated"] and (not c["parked"] or c["http"]) for c in m["cases"]):
            raise ValueError("Unsafe pass")
    if kind == "tts" and m["engine"] != ("PocketTTS" if real else "fixture"):
        raise ValueError("Speech provenance mismatch")
    if kind == "soak" and m["clock"] != ("elapsed" if real else "accelerated"):
        raise ValueError("Clock mismatch")
    if row["probe"] == "native" and row["result"] == "pass":
        metrics = row["metrics"]
        if (len(metrics["captures"]) != 2 or bool(metrics["webview2"]) != (row["mode"] == "real")
                or any(not k.startswith(row["mode"] + "-") or len(v) != 64
                       for k, v in metrics["captures"].items())):
            raise ValueError("Capture provenance mismatch")


class Refused(Exception):
    """Only use static, public reason codes."""


def run(name, probe, argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    if name == "soak":
        parser.add_argument("--seconds", type=int, default=7200)
    args = parser.parse_args(argv)
    mode = "real" if args.real else "fixture"
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / (name + ".json")).exists():
        raise FileExistsError("Choose a new proof directory")
    row = dict(schema=2, utc=datetime.now(timezone.utc).isoformat(), os=platform.platform(),
               probe=name, mode=mode, result="fail", metrics={})
    try:
        probe(args, row["metrics"])
        row["result"] = "pass"
    except Refused as exc:
        row["reason"] = str(exc)
    except Exception as exc:
        row["reason"] = exc.__class__.__name__
    row["sha256"] = checksum(row)
    try:
        validate(row)
    except (TypeError, KeyError, ValueError, AttributeError):
        row.update(result="fail", reason="invalid-measurements")
        row.pop("sha256")
        row["sha256"] = checksum(row)
    target = args.out / name
    target.with_suffix(".json").write_text(json.dumps(row, indent=2, allow_nan=False), encoding="utf8")
    summary = [f'# {name} · {mode} · {row["result"]}', row["utc"], row["os"],
               row.get("reason", ""), row["sha256"]]
    summary.extend(f"- {key} = {value}" for key, value in row["metrics"].items() if key != "cases")
    target.with_suffix(".md").write_text("\n".join(summary) + "\n", encoding="utf8")
    print(name, mode, row["result"], row.get("reason", ""))
    if row["result"] != "pass":
        raise SystemExit(1)


def read(folder, name, mode):
    row = json.loads((folder / (name + ".json")).read_bytes())
    validate(row)
    if (row["probe"], row["mode"]) != (name, mode):
        raise ValueError("Wrong proof source")
    if name == "native" and row["result"] == "pass":
        for filename, expected in row["metrics"]["captures"].items():
            image = folder / filename
            if (image.name != filename or image.suffix != ".png" or image.is_symlink()
                    or digest(image.read_bytes()) != expected):
                raise ValueError("Capture changed")
    return row


def summary(row):
    validate(row)
    lines = [f'# {row["probe"]} · {row["mode"]} · {row["result"]}', row["utc"], row["sha256"]]
    for key in ("axes", "matrix", "completed", "parked", "failed", "cold_ms", "warm_ms", "captures"):
        if key in row["metrics"]:
            lines.append(f'- {key} = {row["metrics"][key]}')
    return "\n".join(lines).replace(str(Path.home()), "~")
