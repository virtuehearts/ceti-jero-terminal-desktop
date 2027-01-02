"""Compare a pristine extracted release with independently reviewed Genesis source."""
import argparse
import hashlib
import json
from pathlib import Path
import re

# Only these reviewed contents may pass, even when both trees drift together.
PINS = {
    "node/genesis_seed.py": "cfa0bd8bf64fefabbdf07c6d35d60aa95818c84c796b62d336d5234d81b17269",
    "MEMORY.md": "e0dc95411a796673c93d7eb19ee7c6780ef778379cafeb74e5737daf4b101df8",
    "AGENT.md": "1899243015522ac10b59e3fb7f57a880ec61b3e63549e9d4f009fb55803420e0",
    "HEARTBEAT.md": "3a27e1e011d5c8bc67e6289ab3394ae8d6d4bb13c9509e454f9933daf064bfde",
    "persona.md": "2bae5a176e6ea38f49189edf006ac26dd0700e22aa3f5fafee866c865b5d744a",
    "node/policy.json": "b16161fa01f1a27ddd92dd0a7407266aa13032aeddd1b5be7c914f60c9dd4bf0",
    "node/policy.py": "e61e8b411fac8c4d4a9c2ace2e4f02035fbd56964f26cacdfb0f5e569f9a54ff",
    "SKILLS.md": "f37cb167a309b28748e2f443b8f3bcf492828b122f9daf60ff1fb5abfe90ff73",
}
PRIVATE = re.compile(r"(?i)\b(?:family|spouse|daughter|children|married|home address|personal phone)\b"
                     r"|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b\d{3}[- .]\d{3}[- .]\d{4}\b")


def scan(root):
    hashes = {}
    public = True
    if not root.is_dir() or root.is_symlink() or (root/"node").is_symlink():
        raise ValueError
    paths = set(root/n for n in PINS)
    for pattern in ("MEMORY*.md","AGENT*.md","HEARTBEAT*.md","persona*.md","SKILLS*.md",
                    "RULES*.md","node/genesis*","node/policy*","node/rules*","genesis-seed*"):
        paths.update(root.glob(pattern))
    for path in paths:
        if path.name == "MEMORY-REVIEW.md":  # design notes outside the shipped seed
            continue
        if path.is_symlink() or path.is_junction():
            raise ValueError
        if not path.exists():
            continue
        if not path.is_file() or path.stat().st_size > 2**20:
            raise ValueError
        name = path.relative_to(root).as_posix()
        data = path.read_bytes().replace(b"\r\n",b"\n")
        hashes[name] = hashlib.sha256(data).hexdigest()
        if PRIVATE.search(data.decode("utf8")) or hashes[name] != PINS.get(name):
            public = False
    return hashes, public


def compare(source, shipped):
    try:
        src, safe = scan(source)
        dst, clean = scan(shipped)
    except (ValueError,OSError):
        return dict(ok=False, public_only=False, error="Missing, linked or unreadable seed inputs")
    return dict(ok=src == dst == PINS and safe and clean, public_only=safe and clean,
                source_pinned=src == PINS, added=sorted(dst.keys()-src.keys()),
                removed=sorted(src.keys()-dst.keys()),
                changed=sorted(k for k in src.keys() & dst.keys() if src[k] != dst[k]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--source",type=Path,default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    report = compare(args.source,args.release)
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(int(not report["ok"]))
