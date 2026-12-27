"""Memory search (0.11): SQLite FTS5 over curated + daily + sessions.

Bounded snapshot for wake context (Hermes-style discipline, our
substrate): MEMORY.md is capped, daily notes and session transcripts
are searched on demand instead of stuffed into context. Promotion
from daily notes to curated MEMORY.md stays Jero-reviewed.
"""
import hashlib, json, re, sqlite3, time
from contextlib import closing
from pathlib import Path

SNAPSHOT_MAX_CHARS = 2200
SOURCES = ("MEMORY.md", "memory", "sessions")

class MemorySearch:
    def __init__(self, root):
        self.root = Path(root)
        self.db_path = self.root / "node-state" / "memory-fts.sqlite"

    def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.db_path)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING "
                   "fts5(path, title, body)")
        db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY "
                   "KEY, sha256 TEXT, indexed_at INTEGER)")
        return db

    def _documents(self):
        docs = []
        curated = self.root / "MEMORY.md"
        if curated.exists(): docs.append(curated)
        for folder in ("memory", "sessions"):
            base = self.root / folder
            if base.exists():
                docs += sorted(p for p in base.rglob("*")
                               if p.is_file() and p.suffix in
                               (".md", ".txt", ".jsonl"))
        return docs

    def index(self):
        """Incremental rebuild by content hash. Returns counts."""
        indexed = skipped = 0
        with closing(self._connect()) as db, db:
            seen = set()
            for path in self._documents():
                rel = str(path.relative_to(self.root)); seen.add(rel)
                raw = path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                row = db.execute("SELECT sha256 FROM files WHERE path=?",
                                 (rel,)).fetchone()
                if row and row[0] == digest:
                    skipped += 1; continue
                text = raw.decode("utf8", "replace")
                db.execute("DELETE FROM docs WHERE path=?", (rel,))
                db.execute("INSERT INTO docs(path,title,body) VALUES(?,?,?)",
                           (rel, path.name, text))
                db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)",
                           (rel, digest, int(time.time())))
                indexed += 1
            stale = [r[0] for r in db.execute("SELECT path FROM files")
                     if r[0] not in seen]
            for rel in stale:
                db.execute("DELETE FROM docs WHERE path=?", (rel,))
                db.execute("DELETE FROM files WHERE path=?", (rel,))
        return {"indexed": indexed, "skipped": skipped,
                "removed": len(stale)}

    @staticmethod
    def _query(query):
        terms = re.findall(r"[A-Za-z0-9_]{2,}", query or "")
        if not terms: raise ValueError("search needs a term")
        return " AND ".join(f'"{t}"' for t in terms[:8])

    @staticmethod
    def _source_boost(path):
        """Deterministic source boost (0.11.20): curated > daily >
        session. Labelled, fixture-tested; not a quality claim."""
        if path == "MEMORY.md":
            return 2.0
        if path.startswith("memory/"):
            return 1.0
        return 0.0

    def search(self, query, limit=10):
        self.index()
        want = max(1, min(int(limit), 50))
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT path, snippet(docs,2,'[',']','…',18), rank "
                "FROM docs WHERE docs MATCH ? ORDER BY rank LIMIT ?",
                (self._query(query), want * 4)).fetchall()
        scored = [{"path": p, "snippet": s, "rank": r,
                   "boost": self._source_boost(p),
                   "score": r - self._source_boost(p)}
                  for p, s, r in rows]
        scored.sort(key=lambda item: item["score"])
        return scored[:want]

    def snapshot(self, max_chars=SNAPSHOT_MAX_CHARS):
        """Keep curated context plus the newest entries from two UTC daily logs."""
        if type(max_chars) is not int or max_chars < 0:
            raise ValueError("Expected a non-negative character budget")
        limit = min(max_chars, SNAPSHOT_MAX_CHARS)
        curated = self.root / "MEMORY.md"
        head = ""
        if curated.is_file() and not curated.is_symlink():
            with curated.open(encoding="utf8", errors="replace") as fh:
                head = fh.read(limit + 1)

        folder = self.root / "memory"
        tails = []
        if not folder.is_symlink():
            daily = sorted(p for p in folder.glob("????-??-??.md")
                           if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.md", p.name)
                           and p.is_file() and not p.is_symlink())
            for path in daily[-2:]:
                with path.open("rb") as fh:
                    # UTF-8 needs at most four bytes per character. Drop a
                    # partial character at the start of the bounded window.
                    fh.seek(max(0, path.stat().st_size - 4 * (limit + 1)))
                    text = fh.read(4 * (limit + 1)).decode("utf8", "ignore")
                    text = text.replace("\r\n", "\n").replace("\r", "\n")
                    if text:
                        tails.append(text[-(limit + 1):])

        full_size = len("\n".join(filter(None, [head, *tails])))
        # Reserve up to half for fresh context, giving unused room back.
        recent = "\n".join(tails)
        room = max(0, limit - int(bool(head and recent)))
        keep = min(len(head), max(room - len(recent), (room + 1) // 2))
        remaining = room - keep
        if len(tails) == 2 and remaining >= 3:
            older, newer = tails
            latest = min(len(newer), max(remaining // 2, remaining - 1 - len(older)))
            recent = older[-(remaining - latest - 1):] + "\n" + newer[-latest:]
        else:
            recent = recent[-remaining:] if remaining else ""
        text = "\n".join(filter(None, [head[:keep], recent]))
        return {"text": text, "chars": len(text), "truncated": full_size > len(text),
                "max_chars": limit}

    def promotion_queue(self):
        path = self.root / "memory" / "promotion-suggestions.md"
        if not path.exists(): return []
        return [line[2:].strip() for line in
                path.read_text("utf8").splitlines()
                if line.startswith("- ")]

    def promote(self, suggestion, approver="jero"):
        """Owner-only promotion into curated MEMORY.md."""
        if approver != "jero":
            raise ValueError("promotion is Jero-reviewed, owner only")
        queue = self.promotion_queue()
        match = [q for q in queue if suggestion in q]
        if not match: raise ValueError("suggestion not in promotion queue")
        curated = self.root / "MEMORY.md"
        line = match[0].replace(" (suggested, not promoted)", "")
        with curated.open("a", encoding="utf8") as fh:
            fh.write(f"\n- {line}\n")
        remaining = [q for q in queue if q != match[0]]
        queue_path = self.root / "memory" / "promotion-suggestions.md"
        queue_path.write_text("".join(f"- {q}\n" for q in remaining),
                              "utf8")
        self.index()
        return {"promoted": line, "remaining": len(remaining)}
