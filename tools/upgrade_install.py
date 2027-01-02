"""Offline in-place upgrade for stopped installs and trusted extracted releases."""
import hashlib
from pathlib import Path
import re
import shutil
import tempfile

from tools.package_release import iter_release_files


def version(root):
    match = re.search(r"Latest packaged release: v(\d+\.\d+\.\d+)\b",
                      (root/"README.md").read_text("utf8"))
    if not match:
        raise ValueError("Upgrade parked. Unknown release version.")
    return tuple(map(int, match[1].split(".")))


def protected(root):
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Upgrade parked. Linked install path.")
        rel = path.relative_to(root)
        if path.is_file() and (rel.parts[0] in {"node-state", "jobs"} or
                               rel.as_posix() in {"node/policy.json", "runtime/desktop.json"}
                               or path.name == "identity.dat"):
            yield rel, hashlib.sha256(path.read_bytes()).digest()


def upgrade(current, release, first_start):
    """Probe the staged installation before the directory swap. Keep rollback."""
    current, release = current.resolve(), release.resolve()
    if current in release.parents or release in current.parents:
        raise ValueError("Select separate installation and release folders")
    if version(release) <= version(current):
        raise ValueError("Refused downgrade or same version. Existing install unchanged.")
    previous = current.with_name(current.name + ".previous")
    if previous.exists() or not (release/"app.py").is_file():
        raise ValueError("Upgrade parked. Check previous backup and release files.")
    saved = dict(protected(current))
    with tempfile.TemporaryDirectory(dir=current.parent) as tmp:
        stage = Path(tmp)/"staged"
        shutil.copytree(current, stage)
        for rel, source in iter_release_files(release):
            if rel in saved or rel.parts[0] == "jobs":
                continue
            target = stage/rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        try:
            if (first_start(stage) is not True or dict(protected(stage)) != saved
                    or dict(protected(current)) != saved):
                raise ValueError("readiness or preservation failed")
        except Exception as exc:
            raise RuntimeError("Upgrade parked. Original install unchanged.") from exc
        current.rename(previous)
        try:
            stage.rename(current)
        except OSError:
            previous.rename(current)
            raise RuntimeError("Upgrade parked. Original install restored.")
    return previous


def startup_check(stage):
    """Offline first-load probe, without starting the scheduler or pairing."""
    import subprocess
    import sys
    command = ("import app; page = app.html(); "
               "raise SystemExit(int(bool(app.STARTUP_ERRORS) or 'ccPortrait' not in page))")
    return subprocess.run([sys.executable, "-c", command], cwd=stage, timeout=90,
                          check=False).returncode == 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    try:
        print("Previous installation retained at", upgrade(args.current, args.release, startup_check))
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(1, f"Upgrade parked. {exc}\n")
