"""Package the CETI Jero Terminal release zip.

Mya runs inside this release; the JT pixel style LoRA ships with it
for the MOSS uncensored stack. Packaging verifies the LoRA hash
first and fails loud if the artifact is missing or mismatched —
a release without its LoRA does not ship silently.
"""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from node import loras  # noqa: E402

EXCLUDE_DIRS = {".git", "runtime", "__pycache__", "node-state",
                "terminal", ".venv"}
EXCLUDE_SUFFIXES = (".sqlite", ".pyc")
EXCLUDE_NAMES = {"identity.dat", "desktop.json"}


def iter_release_files(root):
    for path in sorted(Path(root).rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if path.name in EXCLUDE_NAMES or path.suffix in EXCLUDE_SUFFIXES:
            continue
        yield rel, path


def package(root, out_path):
    checked = loras.package_check(root)  # raises if LoRA missing/bad
    out_path = Path(out_path)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, path in iter_release_files(root):
            z.write(path, rel)
    return checked, out_path


def main(argv=None):
    argv = argv or sys.argv[1:]
    out = argv[0] if argv else "CETI-Jero-Terminal-release.zip"
    try:
        checked, path = package(ROOT, out)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for status in checked:
        print(f"LoRA verified: {status['label']}")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
