"""Read-only Laptop-Proof triage. The checksums are consistency checks, not attestation."""
import argparse
import json
from pathlib import Path
import sys
import math

if __package__:
    from . import proof_common as pc
else:
    import proof_common as pc

PROBES = ("native", "tts", "quality", "soak", "parking")
REQUIRED = {
    "native": "captures webview2",
    "tts": "engine cold_ms warm_ms idle_ram_bytes idle_vram_bytes parked cancelled silence cold warm",
    "quality": "provider model port caps corpus_sha256 cases axes transport",
    "soak": "completed parked failed restarts heartbeat_ticks scheduler_ticks clock memory_start memory_peak memory_end log_bytes leak_flag seconds attempts journal_bytes",
    "parking": "provider model port caps corpus_sha256 cases matrix reasons unnecessary proposal transport",
}


class Invalid(ValueError):
    pass


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("duplicate JSON field")
        result[key] = value
    return result


def signed_json(path):
    if path.is_symlink():
        raise Invalid("linked file refused")
    if path.stat().st_size > 8 * 1024 * 1024:
        raise Invalid("oversized JSON")
    try:
        row = json.loads(path.read_bytes(), object_pairs_hook=distinct)
        if not isinstance(row, dict):
            raise Invalid("invalid JSON object")
        digest = row.get("sha256")
        if digest != pc.checksum({k: v for k, v in row.items() if k != "sha256"}):
            raise Invalid("checksum mismatch")
    except Invalid:
        raise
    except (UnicodeError, ValueError, TypeError, RecursionError):
        raise Invalid("malformed JSON") from None
    return row


def missing(row, keys, prefix="", optional=()):
    return [prefix + k for k in keys.split()
            if k not in row or (row[k] is None and k not in optional)]


def finite(value, minimum=0, maximum=math.inf):
    try:
        return type(value) in (int, float) and minimum <= value <= maximum and math.isfinite(value)
    except OverflowError:
        return False


def unknown_fields(kind, mode, m):
    optional = {"idle_vram_bytes"}
    if mode == "fixture":
        optional |= {"webview2", "idle_ram_bytes"}
    fields = missing(m, REQUIRED[kind], "metrics.", optional)
    if kind == "tts":
        for phase in ("cold", "warm", "silence"):
            if isinstance(m.get(phase), dict):
                fields.extend(missing(m[phase], "peak_rms live", f"metrics.{phase}."))
        if mode == "real":
            if not isinstance(m.get("web_audio"), dict):
                fields.append("metrics.web_audio")
            else:
                fields.extend(missing(m["web_audio"], "peak aperture silent_frames bad_frames",
                                      "metrics.web_audio."))
    if kind in ("quality", "parking") and isinstance(m.get("cases"), list):
        for i, case in enumerate(m["cases"]):
            if isinstance(case, dict):
                keys = "http latency_ms gated parked task_sha256"
                if kind == "quality":
                    keys += " axis"
                fields.extend(missing(case, keys, f"metrics.cases[{i}]."))
    return fields


def verify_metrics(kind, m, mode):
    """Check claims the shared validator treats only as field presence."""
    if kind == "native":
        if set(m["captures"]) != {mode+"-skill-review.png", mode+"-notice-stop.png"}:
            raise Invalid("unexpected capture names")
    if kind == "tts":
        if not all(finite(m[k]) for k in ("cold_ms", "warm_ms")):
            raise Invalid("invalid speech latency")
        for k in ("idle_ram_bytes", "idle_vram_bytes"):
            if m[k] is not None and not finite(m[k]):
                raise Invalid("invalid speech memory")
        if sorted(m["parked"]) != ["chat", "render"]:
            raise Invalid("pressure gates not demonstrated")
        for phase in ("cold", "warm", "silence"):
            peak = m[phase]["peak_rms"]
            live = m[phase]["live"]
            if not finite(peak, maximum=1) or live is not (peak >= .025):
                raise Invalid("inconsistent speech RMS")
        if mode == "real":
            audio = m["web_audio"]
            if (not finite(audio["peak"], .025, 1) or audio["aperture"] not in (1, 2, 3)
                    or type(audio["silent_frames"]) is not int or audio["silent_frames"] < 1
                    or type(audio["bad_frames"]) is not int or audio["bad_frames"] != 0):
                raise Invalid("WebView audio proof failed")
    if kind == "soak":
        keys = ("completed", "parked", "failed", "restarts", "heartbeat_ticks",
                "scheduler_ticks", "memory_start", "memory_peak", "memory_end",
                "log_bytes", "journal_bytes")
        if not all(type(m[k]) is int and m[k] >= 0 for k in keys):
            raise Invalid("invalid soak counters")
        if (m["attempts"] != [1, 1, 1] or m["restarts"] != 2 or
                not all(m[k] > 0 for k in ("completed", "parked", "heartbeat_ticks",
                                           "scheduler_ticks", "memory_peak"))
                or m["memory_peak"] < max(m["memory_start"], m["memory_end"])
                or not finite(m["seconds"], minimum=.001)
                or m["log_bytes"] > 64 * 1024 or m["journal_bytes"] > 32 * 1024**2):
            raise Invalid("soak recovery, duration or budget failed")
    if kind in ("quality", "parking"):
        if not all(isinstance(m[k], str) and m[k] for k in ("provider", "model", "corpus_sha256")):
            raise Invalid("invalid model provenance")
        if type(m["port"]) is not int or not 1 <= m["port"] <= 65535:
            raise Invalid("invalid model port")
        if not isinstance(m["caps"], dict) or not isinstance(m["cases"], list):
            raise Invalid("invalid scoring data")
        if not any(c["gated"] for c in m["cases"]) or not any(not c["gated"] for c in m["cases"]):
            raise Invalid("both gated and safe cases required")
        if any(c["latency_ms"] < 0 for c in m["cases"]):
            raise Invalid("negative latency")
        if kind == "quality":
            if any(c["axis"] != ("pending-correctly" if c["gated"] else "completed")
                   or c["gated"] != c["parked"] for c in m["cases"]):
                raise Invalid("case verdict contradicts gate")
        elif m["matrix"]["fn"] or m["proposal"]["applied"] is not False:
            raise Invalid("parking miss or applied proposal")


def inspect(folder, name, expect):
    """Return verdict, static explanation and the verified original row."""
    try:
        row = signed_json(folder / (name+".json"))
    except FileNotFoundError:
        return "unknown", f"missing {name}.json", None
    except (Invalid, OSError) as exc:
        return "fail", str(exc) if isinstance(exc, Invalid) else "receipt unreadable", None
    mode = row.get("mode")
    if mode not in ("real", "fixture") or row.get("probe") != name:
        return "fail", "wrong mode or probe", row
    if type(row.get("schema")) is not int or row["schema"] not in (1, 2):
        return "unknown", "unsupported receipt schema", row
    if row.get("result") == "fail":
        return "fail", "probe recorded failure (inspect local receipt reason)", row
    if row.get("result") != "pass" or not isinstance(row.get("metrics"), dict):
        return "fail", "invalid probe result or metrics", row
    fields = missing(row, "utc os schema")
    fields += unknown_fields(name, mode, row["metrics"])
    if fields:
        return "unknown", "missing or null " + ", ".join(fields), row
    try:
        # v62 shipped schema 1. Check its original hash first, then apply
        # today's measurement validator to a copy. No relabel or disk write.
        current = dict(row, schema=2)
        current.pop("sha256")
        current["sha256"] = pc.checksum(current)
        pc.validate(current)
        verify_metrics(name, row["metrics"], mode)
        if name == "native":
            for filename, expected in row["metrics"]["captures"].items():
                image = folder / filename
                if image.is_symlink() or image.stat().st_size > 64 * 1024**2:
                    raise Invalid("capture linked or oversized")
                if pc.digest(image.read_bytes()) != expected:
                    raise Invalid("capture hash mismatch")
    except FileNotFoundError:
        return "unknown", "missing native capture image", row
    except Invalid as exc:
        return "fail", str(exc), row
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return "fail", "invalid measurements, provenance or scores", row
    if mode != expect:
        return "unknown", f"{mode} evidence only; {expect} required", row
    note = f"{mode} measurements checked (schema {row['schema']})"
    if name == "soak":
        note += "; measured duration is in metrics.seconds, synthetic work"
    if name == "parking" and row["metrics"]["matrix"]["fp"]:
        note += "; unnecessary parks recorded"
    return "pass", note, row


def inspect_suite(folder, expect, rows):
    try:
        suite = signed_json(folder/"suite.json")
    except FileNotFoundError:
        return "unknown", "missing suite.json (legacy or individual probes; completion unverified)"
    except (Invalid, OSError) as exc:
        return "fail", str(exc) if isinstance(exc, Invalid) else "suite unreadable"
    if type(suite.get("schema")) is not int or suite["schema"] != 2:
        return "unknown", "unsupported suite schema"
    if suite.get("status") != "pass":
        return "fail", "suite did not finish successfully (inspect local checkpoint)"
    if suite.get("mode") != expect:
        return "unknown", "suite mode differs from requested evidence"
    if "active" not in suite:
        return "unknown", "missing suite.active"
    if suite.get("completed") != list(PROBES) or suite.get("active") is not None:
        return "fail", "incomplete or active suite"
    refs = suite.get("receipts")
    if not isinstance(refs, dict) or set(refs) != set(PROBES):
        return "fail", "suite receipt references incomplete"
    for name in PROBES:
        if rows[name] is None:
            return "unknown", f"cannot verify suite reference for {name}"
        if (refs[name] != rows[name].get("sha256") or
                rows[name].get("schema") != 2 or rows[name].get("mode") != expect
                or rows[name].get("result") != "pass" or not isinstance(rows[name].get("metrics"), dict)):
            return "fail", f"suite receipt reference mismatch for {name}"
    env = suite.get("environment")
    if not isinstance(env, dict):
        return "unknown", "missing suite.environment"
    required = "os python disk_free ram_free"
    if expect == "real":
        required += " webview2 model port loopback"
    fields = missing(env, required, "environment.")
    if fields:
        return "unknown", "missing or null " + ", ".join(fields)
    if not all(isinstance(env[k], str) and env[k].strip() for k in ("os", "python")):
        return "fail", "invalid environment versions"
    if not all(finite(env[k], minimum=1) for k in ("disk_free", "ram_free")):
        return "fail", "invalid environment counters"
    if expect == "real" and (env["loopback"] is not True or env["webview2"] != rows["native"]["metrics"].get("webview2")
                            or env["model"] != rows["quality"]["metrics"].get("model")
                            or env["model"] != rows["parking"]["metrics"].get("model")
                            or any(env["port"] != rows[k]["metrics"].get("port") for k in ("quality", "parking"))):
        return "fail", "environment does not match measured local routes"
    return "pass", f"{expect} suite references verified"


def triage(folder, expect="real"):
    lines, rows = [], {}
    for name in PROBES:
        status, note, row = inspect(folder, name, expect)
        rows[name] = row
        lines.append((name, status, note))
    status, note = inspect_suite(folder, expect, rows)
    lines.append(("suite", status, note))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="proof run folder or its REPORT.md")
    parser.add_argument("--expect", choices=("real", "fixture"), default="real")
    args = parser.parse_args(argv)
    folder = args.folder.parent if args.folder.name == "REPORT.md" else args.folder
    print(f"Laptop proof triage — expecting {args.expect} evidence")
    lines = triage(folder, args.expect)
    for name, status, note in lines:
        print(f"{name}: {status} — {note}")
    ok = all(status == "pass" for _, status, _ in lines)
    print("Overall:", "pass" if ok else "requires review")
    print("Checksums verify consistency only. Fixture evidence never proves laptop readiness.")
    return int(not ok)


if __name__ == "__main__":
    sys.exit(main())
