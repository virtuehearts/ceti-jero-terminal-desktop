"""Run the full test suite in CI, naming failures as annotations.

Job logs need admin rights to download; ::error:: annotations are
visible through the public check-runs API, so a red Windows job
still says which test failed.
"""
import subprocess
import sys


def main():
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    sys.stdout.write(proc.stdout)
    if proc.returncode:
        for line in proc.stdout.splitlines():
            if line.startswith(("FAIL:", "ERROR:")):
                print(f"::error::{line.strip()}")
        tail = [l for l in proc.stdout.splitlines()
                if l.startswith(("Ran ", "FAILED", "OK"))]
        for line in tail:
            print(f"::error::{line.strip()}")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
