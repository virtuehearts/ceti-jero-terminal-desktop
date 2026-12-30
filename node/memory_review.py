"""Desktop-only, confirmed changes. Private packs are mounted read-only."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from .autonomy_stop import require_desktop
from .genesis_seed import SEED_LINES, MARKER
from .identity import verify

LOCK = threading.Lock()
RELEASE = Path(__file__).resolve().parents[1]


def canonical(domain, body):
    return b"ceti/memory/" + domain + b"/v1\0" + json.dumps(body, sort_keys=True).encode()


def checked(identity, domain, entry):
    body = entry["body"]
    if not verify(identity.public_key.hex(), canonical(domain, body), entry["signature"]):
        raise ValueError("Memory signature refused")
    return body


def import_pack(path, identity, root, sensitive):
    """No copying to the release, no signer selected by the pack."""
    path = Path(path)
    if not path.is_absolute() or str(path).startswith(("//", "\\\\")) or path.is_symlink():
        raise ValueError("Use a local absolute pack path")
    path = path.resolve(strict=True)
    if (not path.is_file() or path.suffix != ".myapack" or path.stat().st_size > 65536
            or any(p in path.parents for p in (RELEASE, Path(root).resolve()))
            or any((p / ".git").exists() or (p / "app.py").exists() and (p / "node").is_dir()
                   for p in path.parents)):
        raise ValueError("Pack must be outside the repository, runtime and release")
    with path.open("rb") as f:
        body = checked(identity, b"private", json.loads(f.read(65537)))
    if (not isinstance(body, list) or not 1 <= len(body) <= 100 or
            any(not isinstance(s, str) or not 1 <= len(s.strip()) <= 240 or
                len(s.splitlines()) != 1 or sensitive(s) for s in body)):
        raise ValueError("Invalid local pack")
    return body


def _write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Review:
    def __init__(self, root, identity):
        self.root, self.identity = Path(root), identity
        self.file = self.root / "MEMORY.md"
        self.folder = self.root / "node-state" / "memory-receipts"

    def _read(self):
        if self.file.is_symlink() or self.folder.is_symlink() or self.folder.parent.is_symlink():
            raise ValueError("Linked memory path refused")
        return self.file.read_bytes()

    def pending(self):
        from .memory_search import MemorySearch
        from .promotions import PromotionQueue
        from .local_chat import sensitive
        from .recall_lines import lines, citation
        self._read()
        suggestions = MemorySearch(self.root).promotion_queue()
        suggestions += [s["text"] for s in PromotionQueue(self.root).list() if s["state"] == "review"]
        curated = [dict(line=r["line"], label=citation(r), text=r["text"])
                   for r in lines(self.root, sensitive) if r["trust"] == "curated"]
        last = self._latest()
        return dict(curated=curated, suggestions=[s[:240] for s in suggestions if not sensitive(s)][:20],
                    restore=last["line"].strip() if last else None)

    def _latest(self):
        # Undo only a matching snapshot. This permits multiple LIFO restores.
        digest = sha256(self._read()).hexdigest()
        for path in sorted(self.folder.glob("*.json"), reverse=True):
            if path.is_symlink():
                raise ValueError("Invalid archive")
            row = checked(self.identity, b"archive", json.loads(path.read_bytes()))
            if row["operation"] == "archive" and row["after"] == digest:
                return row

    def change(self, operation, index, *, channel, confirm):
        from .local_chat import sensitive
        require_desktop(channel)
        with LOCK:
            before = self._read()
            rows = before.decode().splitlines(keepends=True)
            if operation == "archive" and type(index) is int and 1 <= index <= len(rows):
                line = rows.pop(index - 1)
                text = line.strip().removeprefix("- ")
                if (not text or len(text) > 240 or text in SEED_LINES or line.startswith("#")
                        or MARKER in line or sensitive(line)):
                    raise ValueError("Only short curated notes can be archived")
                after = "".join(rows).encode()
            elif operation == "restore":
                previous = self._latest()
                if not previous:
                    raise ValueError("No matching signed archive")
                index, line = previous["index"], previous["line"]
                rows.insert(index - 1, line)
                after = "".join(rows).encode()
                if sha256(after).hexdigest() != previous["before"]:
                    raise ValueError("Restore mismatch")
            else:
                raise ValueError("Unknown memory operation")
            if confirm(operation, index, line.strip()) is not True or self._read() != before:
                raise ValueError("Cancelled or memory changed")
            stamp = time.time_ns()
            body = dict(operation=operation, index=index, line=line, timestamp=stamp,
                        before=sha256(before).hexdigest(), after=sha256(after).hexdigest())
            receipt = dict(body=body, signature=self.identity.sign(canonical(b"archive", body)))
            self.folder.mkdir(parents=True, exist_ok=True)
            _write(self.folder / f"{stamp}.json", json.dumps(receipt).encode())
            if self._read() != before:
                raise ValueError("Memory changed")
            _write(self.file, after)
            return receipt
