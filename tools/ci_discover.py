"""One unbuffered unittest invocation. Preserve a body-free failure artifact."""
from pathlib import Path
import re
import subprocess
import sys


def run(command, path):
    total = skipped = reasons = 0
    ok = failed = False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf8") as report:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf8", errors="replace")
        with proc.stdout as output:
            for line in output:
                print(line, end="", flush=True)
                text = line.strip()
                failure = text.startswith(("FAIL:", "ERROR:", "FAILED", "UNEXPECTED SUCCESS:"))
                retry = re.match(r"retrying failed test\b", text, re.I)
                skip = re.search(r"\.\.\. skipped (.*)$", text)
                if skip:
                    if skip[1].strip("'\" "):
                        reasons += 1
                    else:
                        failure = True
                count = re.match(r"Ran (\d+) tests? in ", text)
                if count:
                    total = int(count[1])
                if text == "OK" or text.startswith("OK ("):
                    ok = True
                    n = re.search(r"skipped=(\d+)", text)
                    skipped = int(n[1]) if n else 0
                if failure or retry or skip or count or text.startswith("OK"):
                    print(text, file=report, flush=True)
                if failure or retry:
                    failed = True
                    print("::error::" + text.replace("%", "%25"), flush=True)
        code = proc.wait()
        if failed or code or not total or not ok or reasons != skipped:
            summary = f"Discovery failed or incomplete. Ran {total}, {reasons} documented skips."
            print("::error::" + summary)
            print(summary, file=report)
            return code or 1
        summary = f"{total - skipped} passed, 0 failed, {skipped} skipped ({total} ran)"
        print("::notice::" + summary)
        print(summary, file=report)
        return 0


def main():
    root = "--root" in sys.argv[1:]
    suite = ["test_desktop", "test_worker"] if root else ["discover", "-s", "tests"]
    return run([sys.executable, "-X", "utf8", "-u", "-m", "unittest", *suite, "-v"],
               Path("ci-results") / ("root.txt" if root else "discover.txt"))


if __name__ == "__main__":
    raise SystemExit(main())
