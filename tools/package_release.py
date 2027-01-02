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

import logging
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from node import loras  # noqa: E402

RELEASE_FILES = {
    ".gitignore", "AGENT.md", "LICENSE", "SECURITY.md", "Background worker.cmd", "CHANGELOG.md",
    "HEARTBEAT.md", "MEMORY.md", "READ ME FIRST.txt", "README.md",
    "Start CETI - Jero-terminal.cmd", "Terminal-pack-license.txt",
    "app.py", "assets.json", "chamber.py", "core.py", "index.html",
    "mya-03.wav", "mya-mirror.webp", "persona.md", "SPEECH.md",
    "requirements.txt", "setup.ps1", "speak.py",
    "Install Kaggle.cmd", "Install Voice.cmd", "Install WhatsApp.cmd",
    "WINDOWS-SETUP.md", "QUEUE-RECOVERY.md", "SKILLS.md", "runtime_check.py",
    "autostart.ps1", "REMOTE.md", "ROUTER.md", "tunnel.ps1",
    "VAULT.md", "HEAD-TO-HEAD-PROTOCOL.md", "COMPARISON.md", "RELEASE-CANDIDATE.md", "CAPABILITIES.md", "LAPTOP-FIRST-RUN.md", "injection_battery.json", "head-to-head-protocol.json", "head-to-head-protocol-v2.json",
    "test_desktop.py", "test_worker.py",
    "Studio/archive.md",
    "jobs/README.md", "jobs/decisions/.gitkeep",
    "jobs/proposals/.gitkeep", "jobs/results/.gitkeep",
}
# Review new shipped files explicitly. Never infer inclusion from a used checkout.
SHIPPED = frozenset(Path(__file__).with_name("release-files.txt").read_text(
    encoding="utf8").splitlines())
RELEASE_DIRS = {"node", "World", "assets", "Previews", "skills", "android",
                "music", "tools", "bridge", "loras", "tests"}
EXCLUDE_DIRS = {".git", "runtime", "__pycache__", "node-state", "docs",
                "terminal", ".venv", "node_modules", "whatsapp-session",
                "session", "sessions"}
EXCLUDE_SUFFIXES = (".sqlite", ".pyc", ".zip", ".dat", ".gguf",
                    ".safetensors", ".ed25519", ".key", ".pem", ".p12",
                    ".token")
EXCLUDE_NAMES = {"identity.dat", "desktop.json", ".env",
                 "provenance.json"}
# Data files whose name carries a credential/session token never
# ship, wherever a used checkout dropped them (0.11.11). Code and
# docs that merely discuss tokens (node/identity.py) still ship.
_SECRET_STEM = re.compile(
    r"(^|[-_.])(token|secret|credential|credentials|session|"
    r"identity|private[-_]?key)([-_.]|$)", re.I)
_CODE_SUFFIXES = {".py", ".js", ".md", ".html", ".css"}


def _lora_files(root):
    """Only manifest-declared LoRA artifacts may ship from loras/."""
    allowed = {"loras/manifest.json", "loras/README.md"}
    try:
        manifest = json.loads(
            (Path(root) / "loras" / "manifest.json")
            .read_text("utf-8"))
        for item in manifest.get("loras", []):
            for name in (item.get("files") or {}).values():
                allowed.add(f"loras/{name}")
    except (OSError, ValueError):
        logging.getLogger(__name__).warning("LoRA manifest unavailable for file selection")
    return allowed


def _video_files(root):
    """Only manifest-declared emotion clips ship from assets/video/."""
    allowed = {"assets/video/manifest.json"}
    try:
        manifest = json.loads(
            (Path(root) / "assets" / "video" / "manifest.json")
            .read_text("utf-8"))
        for item in manifest.get("sets", []):
            for spec in (item.get("clips") or {}).values():
                name = (spec or {}).get("path", "")
                if name and "/" not in name and "\\" not in name:
                    allowed.add(f"assets/video/{name}")
    except (OSError, ValueError):
        logging.getLogger(__name__).warning("Video manifest unavailable for file selection")
    return allowed


def _allowed(rel, lora_files=(), video_files=()):
    parts = rel.parts
    if any(part in EXCLUDE_DIRS for part in parts):
        return False
    if rel.name in EXCLUDE_NAMES or rel.name.startswith(".env"):
        return False
    if rel.name.startswith(("id_rsa", "id_ed25519")):
        return False
    if rel.suffix.lower() not in _CODE_SUFFIXES \
            and _SECRET_STEM.search(rel.stem):
        return False
    if parts[:2] == ("assets", "sprites"):
        return False  # local sprite pack never rides a release zip
    if parts[:2] == ("assets", "video"):
        return rel.as_posix() in video_files  # shipped emotion clips only
    if parts[0] == "loras":
        return rel.as_posix() in lora_files
    if rel.suffix in EXCLUDE_SUFFIXES:
        return False
    if rel.as_posix() in RELEASE_FILES:
        return True
    return parts[0] in RELEASE_DIRS and rel.as_posix() in SHIPPED


def iter_release_files(root):
    root = Path(root)
    lora_files = _lora_files(root)
    video_files = _video_files(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue  # symlinks never ride along (0.11.11)
        rel = path.relative_to(root)
        # A symlinked directory component is also a leak path.
        cursor = root
        linked = False
        for part in rel.parts[:-1]:
            cursor = cursor / part
            if cursor.is_symlink():
                linked = True
                break
        if not linked and _allowed(rel, lora_files, video_files):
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
    # Reproducible archive (0.11.11): sorted entries, fixed
    # timestamp/permissions, fixed compression — two builds of
    # the same tree hash identically regardless of file mtimes.
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as z:
        for rel, path in iter_release_files(root):
            info = zipfile.ZipInfo(rel.as_posix(), date_time=(1980, 1, 1,
                                                         0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            z.writestr(info, path.read_bytes())
    return checked, out_path


def main(argv=None):
    argv = argv or sys.argv[1:]
    out = argv[0] if argv else str(
        ROOT.parent / "CETI-Jero-Terminal-release.zip")
    try:
        checked, path = package(ROOT, out)
    except OSError as exc:
        print(f"Release blocked ({type(exc).__name__}). Check source and output permissions.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for status in checked:
        print(f"LoRA verified: {status['label']}")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
