#!/usr/bin/env python3
"""Fetch/install the JT pixel LoRA GGUF, sha256-verified.

The binary is too large for git. Download it from the private
Drive link in loras/manifest.json (Jero's account), then:

    python tools/fetch_lora.py --from-file <downloaded.gguf>

The file is installed to loras/ only if size and sha256 match the
manifest exactly; mismatch fails loud and installs nothing.
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from node import loras  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-file", required=True)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--name", default="jtpixel-style")
    args = ap.parse_args()
    root = Path(args.root)
    try:
        return install(root, args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Install blocked ({type(exc).__name__}). Check loras/manifest.json, GGUF file and permissions.",
              file=sys.stderr)
        return 1


def install(root, args):
    manifest = loras.load_manifest(root)
    lora = next((x for x in manifest["loras"] if x["name"] == args.name), None)
    if lora is None:
        raise SystemExit(f"unknown LoRA: {args.name}")
    src = Path(args.from_file)
    if not src.is_file():
        raise SystemExit("GGUF file not found. Select a downloaded file.")
    size = src.stat().st_size
    if size != lora["size_bytes"]:
        raise SystemExit(
            f"size mismatch: {size} != manifest {lora['size_bytes']}")
    digest = loras.sha256_file(src)
    if digest != lora["sha256"]:
        raise SystemExit(
            f"sha256 mismatch: {digest} != manifest {lora['sha256']} "
            "— refusing to install")
    dest = root / "loras" / lora["files"]["gguf"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    status = loras.lora_status(root, args.name)
    print(status["label"])
    return 0 if status["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
