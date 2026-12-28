#!/usr/bin/env python3
"""Living-HUD sprite pack helper (anchors measured by Neon, 2026-12-28).

  validate MANIFEST [--dir DIR]  schema/loader rules + file size/sha pins
  pin      MANIFEST [--dir DIR]  fill exact size + lowercase sha256 in place
  crop     [--out DIR]           crop the 16 reference boxes from local masters

Alignment stays UNVERIFIED until the desktop loader test runs on painted
layers. No hashes are invented: pin reads the real files or fails loud.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from node import hud_sprites  # noqa: E402


def load_manifest(path):
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= 65536:
        raise ValueError("manifest outside 64 KiB budget")
    doc = json.loads(raw)
    if (set(doc) != {"version", "sets"} or type(doc["version"]) is not int
            or doc["version"] != 1 or not isinstance(doc["sets"], list)
            or not 1 <= len(doc["sets"]) <= 12):
        raise ValueError("invalid sprite manifest header")
    seen = set()
    for item in doc["sets"]:
        key = hud_sprites.validate(item)
        if key in seen:
            raise ValueError(f"duplicate artwork {key}")
        seen.add(key)
    return doc


def check_files(doc, folder, fill=False):
    problems = []
    for item in doc["sets"]:
        for layer, spec in item["layers"].items():
            path = folder / spec["path"]
            if not path.is_file() or path.is_symlink():
                problems.append(f"missing {spec['path']}")
                continue
            raw = path.read_bytes()
            if not 0 < len(raw) <= 65536:
                problems.append(f"{spec['path']} outside 64 KiB budget")
                continue
            digest = hashlib.sha256(raw).hexdigest()
            if fill:
                spec["size"], spec["sha256"] = len(raw), digest
            else:
                if "size" in spec and spec["size"] != len(raw):
                    problems.append(f"{spec['path']} size mismatch")
                if "sha256" in spec and spec["sha256"] != digest:
                    problems.append(f"{spec['path']} sha256 mismatch")
    return problems


def cmd_validate(args):
    doc = load_manifest(args.manifest)
    folder = Path(args.dir) if args.dir else Path(args.manifest).parent
    problems = check_files(doc, folder)
    for problem in problems:
        print("FAIL", problem)
    print(f"{len(doc['sets'])} sets, {sum(len(s['layers']) for s in doc['sets'])} layers, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_pin(args):
    doc = load_manifest(args.manifest)
    folder = Path(args.dir) if args.dir else Path(args.manifest).parent
    problems = check_files(doc, folder, fill=True)
    if problems:
        for problem in problems:
            print("FAIL", problem)
        return 1
    Path(args.manifest).write_text(json.dumps(doc, indent=2) + "\n", "utf8")
    print("pinned size + sha256 for every layer")
    return 0


def cmd_crop(args):
    try:
        from PIL import Image
    except ImportError:
        print("FAIL Pillow required for crop (pip install Pillow)")
        return 1
    data = json.loads((ROOT / "docs/living-hud-anchors.json").read_text("utf8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    made = 0
    for item in data["sets"]:
        master = ROOT / item["master"]
        image = Image.open(master)
        if list(image.size) != item["canvas"]:
            print(f"FAIL {item['master']} is {image.size}, anchors measured on "
                  f"{tuple(item['canvas'])}; refusing to crop")
            return 1
        for feature, box in item["crops"].items():
            name = f"{item['target']}-{item['expression']}-{feature}-ref.png"
            image.crop(tuple(box)).save(out / name)
            made += 1
    print(f"cropped {made} reference boxes into {out} "
          "(paint layers from these; alignment UNVERIFIED until loader test)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("validate", cmd_validate), ("pin", cmd_pin)):
        p = sub.add_parser(name)
        p.add_argument("manifest")
        p.add_argument("--dir", help="layer directory (default: manifest folder)")
        p.set_defaults(func=func)
    p = sub.add_parser("crop")
    p.add_argument("--out", default="sprite-refs")
    p.set_defaults(func=cmd_crop)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("FAIL", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
