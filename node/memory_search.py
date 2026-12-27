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

    def search(self, query, limit=10):
        self.index()
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT path, snippet(docs,2,'[',']','…',18), rank "
                "FROM docs WHERE docs MATCH ? ORDER BY rank LIMIT ?",
                (self._query(query), max(1, min(int(limit), 50)))).fetchall()
        return [{"path": p, "snippet": s, "rank": r} for p, s, r in rows]

    def snapshot(self, max_chars=SNAPSHOT_MAX_CHARS):
        """Bounded wake snapshot: curated memory head + recent daily."""
        parts = []
        curated = self.root / "MEMORY.md"
        if curated.exists():
            parts.append(curated.read_text("utf8", "replace"))
        daily = sorted((self.root / "memory").glob("*.md")) \
            if (self.root / "memory").exists() else []
        for path in daily[-2:]:
            if path.name == "promotion-suggestions.md": continue
            parts.append(path.read_text("utf8", "replace"))
        text = "\n".join(parts)
        return {"text": text[:max_chars], "chars": min(len(text), max_chars),
                "truncated": len(text) > max_chars,
                "max_chars": max_chars}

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
