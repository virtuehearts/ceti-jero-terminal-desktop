"""Run each probe in a fresh process and assemble the public summaries."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

from proof_common import ROOT, validate

STEPS = (("native", "proof_native_dialog"), ("tts", "proof_tts_residency"),
         ("quality", "proof_live_quality"), ("soak", "proof_soak"), ("parking", "audit_parking"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true")
    parser.add_argument("--seconds", type=int, default=7200)
    parser.add_argument("--out", type=Path, default=Path.home()/"CETI-Proof")
    args = parser.parse_args()
    mode = "real" if args.real else "fixture"
    directory = args.out.resolve()/(mode+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True)
    print(directory, flush=True)
    failed = []
    for name, script in STEPS:
        command = [sys.executable, "-s", str(ROOT/"tools"/(script+".py")), "--out", str(directory)]
        if args.real:
            command.append("--real")
        if name == "soak":
            command.extend(["--seconds", str(args.seconds)])
        result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1", PYTHONPATH=""))
        try:
            row = json.loads((directory/(name+".json")).read_text(encoding="utf8"))
            validate(row)
            if row["mode"] != mode or row["probe"] != name:
                raise ValueError("Wrong proof source")
            text = (directory/(name+".md")).read_text(encoding="utf8")
            if result.returncode or row["result"] != "pass":
                failed.append(name)
        except (OSError, ValueError, KeyError, TypeError):
            text = f"# {name} · {mode} · missing or invalid receipt"
            failed.append(name)
        with (directory/"REPORT.md").open("a", encoding="utf8") as report:
            report.write(text+"\n\n")
    print(directory/"REPORT.md")
    if failed:
        sys.exit("Review failures: "+", ".join(failed))


if __name__ == "__main__":
    main()
