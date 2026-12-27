"""Package the CETI Jero Terminal release zip.

Mya runs inside this release; the JT pixel style LoRA ships with it
for the MOSS uncensored stack. Packaging verifies the LoRA hash
first and fails loud if the artifact is missing or mismatched —
a release without its LoRA does not ship silently.

0.9.2 (Astra #12): explicit release allowlist, built outside the
source directory. Local workspace data (Studio output, job history,
runtime state, the archive itself) can never ride along, including
when packaging from a previously used checkout.
"""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from node import loras  # noqa: E402

RELEASE_FILES = {
    ".gitignore", "AGENT.md", "Background worker.cmd", "CHANGELOG.md",
    "HEARTBEAT.md", "MEMORY.md", "READ ME FIRST.txt", "README.md",
    "Start CETI - Jero-terminal.cmd", "Terminal-pack-license.txt",
    "app.py", "assets.json", "chamber.py", "core.py", "index.html",
    "mya-03.wav", "mya-mirror.webp", "persona.md", "SPEECH.md",
    "requirements.txt", "setup.ps1", "speak.py",
    "Install Kaggle.cmd", "Install Voice.cmd", "Install WhatsApp.cmd",
    "WINDOWS-SETUP.md", "QUEUE-RECOVERY.md", "SKILLS.md", "runtime_check.py",
    "autostart.ps1", "REMOTE.md", "ROUTER.md", "tunnel.ps1",
    "VAULT.md", "HEAD-TO-HEAD-PROTOCOL.md", "injection_battery.json", "head-to-head-protocol.json",
    "test_desktop.py", "test_worker.py",
    "Studio/archive.md",
    "jobs/README.md", "jobs/decisions/.gitkeep",
    "jobs/proposals/.gitkeep", "jobs/results/.gitkeep",
}
RELEASE_DIRS = {"node", "World", "assets", "Previews", "skills", "android",
                "music", "tools", "bridge", "loras", "tests"}
EXCLUDE_DIRS = {".git", "runtime", "__pycache__", "node-state", "docs",
                "terminal", ".venv", "node_modules", "whatsapp-session"}
EXCLUDE_SUFFIXES = (".sqlite", ".pyc", ".zip", ".dat", ".gguf",
                    ".safetensors", ".ed25519")
EXCLUDE_NAMES = {"identity.dat", "desktop.json", ".env"}


def _allowed(rel):
    parts = rel.parts
    if any(part in EXCLUDE_DIRS for part in parts):
        return False
    if rel.name in EXCLUDE_NAMES:
        return False
    # Verified LoRA artifacts ship from loras/ despite model suffixes.
    if rel.suffix in EXCLUDE_SUFFIXES and parts[0] != "loras":
        return False
    if str(rel) in RELEASE_FILES:
        return True
    return len(parts) > 1 and parts[0] in RELEASE_DIRS


def iter_release_files(root):
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if _allowed(rel):
            yield rel, path


def package(root, out_path):
    root = Path(root).resolve()
    out_path = Path(out_path).resolve()
    if out_path == root or root in out_path.parents:
        raise ValueError(
            "release archive must be built outside the source "
            f"directory (got {out_path} inside {root})")
    checked = loras.package_check(root)  # raises if LoRA missing/bad
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, path in iter_release_files(root):
            z.write(path, rel)
    return checked, out_path


def main(argv=None):
    argv = argv or sys.argv[1:]
    out = argv[0] if argv else str(
        ROOT.parent / "CETI-Jero-Terminal-release.zip")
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
