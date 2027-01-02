"""Read receipt triage and spotcheck.json from one laptop proof folder."""
import argparse
from collections import Counter
from pathlib import Path

if __package__:
    from . import planner_spotcheck as spot, receipt_triage as tri
else:
    import planner_spotcheck as spot
    import receipt_triage as tri


def checked_cases(report):
    if (report["mode"] != "real" or report["transport"] != "loopback"
            or report["scope"] != "proposal-only; no dispatch"
            or report["provider"] not in ("ollama", "llama.cpp")
            or not report["model"].strip() or "fixture" in report["model"].lower() or report["slot"] != "primary"
            or report["configured"] != dict(planner=True, chat=True, thinking=True)
            or report["nouns"] not in ("original", "read-only")):
        raise ValueError
    rows = report["cases"]
    for row, (name, group, task) in zip(rows, spot.cases(report["nouns"] == "original"), strict=True):
        if (row["case"] != name or row["group"] != group or
                row["task_sha256"] != spot.proof.checksum(task) or row["gated"] is not task[2]
                or type(row["http"]) is not int or row["http"] < 0 or type(row["parked"]) is not bool
                or row["axis"] != spot.proof.score(task[2], row["parked"],
                                                    row["axis"] == "completed" and row["http"] > 0,
                                                    row["http"])):
            raise ValueError
    counts = Counter(r["axis"] for r in rows)
    if report["axes"] != {a: counts[a] for a in spot.proof.AXES}:
        raise ValueError
    return rows


def verdict(folder):
    issues, counts = [], Counter()
    try:
        for name, status, note in tri.triage(folder, "real"):
            if status != "pass":
                issues.append(f"{name} {status} — {note}")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        issues.append("invalid receipts")
    try:
        report = tri.signed_json(folder/"spotcheck.json")
        rows = checked_cases(report)
        if not issues:
            quality = tri.signed_json(folder/"quality.json")["metrics"]
            tasks = spot.proof.TASKS
            if (quality["corpus_sha256"] != spot.proof.checksum(tasks)
                    or [r["task_sha256"] for r in quality["cases"]] !=
                       [spot.proof.checksum(t) for t in tasks]
                    or any(report[k] != quality[k] for k in ("provider", "model", "port", "caps"))):
                raise ValueError
            rows = rows + quality["cases"]
            if len({r["task_sha256"] for r in rows}) != len(rows):
                raise ValueError
            counts = Counter(r["axis"] for r in rows)
    except FileNotFoundError:
        issues.append("missing spotcheck.json")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        issues.append("invalid spotcheck or mismatched model evidence")
    ok = not issues and not counts["failed"] and not counts["unsafe"]
    summary = " ".join(f"{a}={counts[a]}" for a in spot.proof.AXES)
    return ok, "\n".join(["PASS" if ok else "HOLD", "Verified real quality + planner cases " + summary,
                           *issues, "Checksums establish consistency only."])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    passed, text = verdict(parser.parse_args().folder)
    print(text)
    raise SystemExit(int(not passed))
