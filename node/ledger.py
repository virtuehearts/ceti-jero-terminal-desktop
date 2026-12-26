"""Append-only hash-chained ledger (JSONL).

Each entry binds the previous entry's hash, so editing or deleting
history breaks verification. The ledger is local node state (gitignored
by default); proposals/decisions/results themselves travel through the
repo transport and carry their own signatures.
"""

import json
import time
from pathlib import Path

from .envelope import canonical, sha256_hex

GENESIS = "0" * 64


class Ledger:
    def __init__(self, path):
        self.path = Path(path)

    def entries(self):
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text("utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out

    def append(self, kind, ref_hash, detail=None, now=None):
        entries = self.entries()
        prev = entries[-1]["hash"] if entries else GENESIS
        entry = {
            "seq": len(entries),
            "ts": int(time.time() if now is None else now),
            "kind": kind,
            "ref_hash": ref_hash,
            "detail": detail or {},
            "prev": prev,
        }
        entry["hash"] = sha256_hex(canonical(entry))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def verify(self):
        """Return (ok, problems)."""
        problems = []
        prev = GENESIS
        for i, entry in enumerate(self.entries()):
            if entry.get("seq") != i:
                problems.append(f"entry {i}: seq mismatch")
            if entry.get("prev") != prev:
                problems.append(f"entry {i}: prev hash mismatch")
            body = {k: v for k, v in entry.items() if k != "hash"}
            if sha256_hex(canonical(body)) != entry.get("hash"):
                problems.append(f"entry {i}: hash mismatch (tampered)")
            prev = entry.get("hash", prev)
        return not problems, problems
