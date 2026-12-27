"""Append-only hash-chained ledger (JSONL).

Each entry binds the previous entry's hash, so editing or deleting
history breaks verification. The ledger is local node state (gitignored
by default); proposals/decisions/results themselves travel through the
repo transport and carry their own signatures.
"""

import json
import os
import sqlite3
from contextlib import closing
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
        return self._append(kind, ref_hash, detail, now, False)

    def record_once(self, kind, ref_hash, detail):
        return self._append(kind, ref_hash, detail, None, True)

    def _append(self, kind, ref_hash, detail, now, unique):
        # Serialize the read-tail + append across processes, even on Windows.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.path) + ".lock", timeout=15)) as lock, lock:
            lock.execute("BEGIN IMMEDIATE")
            entries = self.entries()
            if unique:
                for entry in entries:
                    if entry["kind"] == kind and entry["ref_hash"] == ref_hash:
                        return entry
            return self._write(entries, kind, ref_hash, detail, now)

    def _write(self, entries, kind, ref_hash, detail, now):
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
            f.flush()
            os.fsync(f.fileno())
        return entry

    def verify(self):
        """Return (ok, problems)."""
        problems = []
        prev = GENESIS
        try:
            entries = self.entries()
        except ValueError:
            return False, ["Unreadable ledger entry"]
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                return False, [f"entry {i}: malformed"]
            if entry.get("seq") != i:
                problems.append(f"entry {i}: seq mismatch")
            if entry.get("prev") != prev:
                problems.append(f"entry {i}: prev hash mismatch")
            body = {k: v for k, v in entry.items() if k != "hash"}
            if sha256_hex(canonical(body)) != entry.get("hash"):
                problems.append(f"entry {i}: hash mismatch (tampered)")
            prev = entry.get("hash", prev)
        return not problems, problems
