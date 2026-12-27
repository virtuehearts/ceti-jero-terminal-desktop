#!/usr/bin/env python3
"""Android lite proof measurement harness (0.11.7, Grok build round).

Runs on the Pixel side (or anywhere) and emits the measurement record
node/android_proof.py validates. --fixture emits a clearly labelled
fixture record (never a proof, never usable). A real run needs the
pinned GGUF + llama.cpp Android + TTS on device; those numbers are
measured there, not invented here.

Usage:
  python measure.py --fixture
  python measure.py --thermal-log thermal.csv   # summarize a log
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from node import android_proof


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true",
                        help="emit labelled fixture record")
    parser.add_argument("--thermal-log",
                        help="CSV t_s,temp_c,ram_mb to summarize")
    args = parser.parse_args(argv)
    if args.thermal_log:
        text = Path(args.thermal_log).read_text("utf8")
        print(json.dumps(android_proof.parse_thermal_log(text),
                         indent=2, sort_keys=True))
        return 0
    if args.fixture:
        record = android_proof.fixture_record()
        ok, problems = android_proof.validate_measurement(record)
        print(json.dumps({"record": record, "valid_proof": ok,
                          "problems": problems},
                         indent=2, sort_keys=True))
        return 0
    parser.error("nothing measured: pass --fixture or --thermal-log; "
                 "real device numbers come from the Pixel run")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
