"""CETI-node vector memory for desktop Mya.

Same substrate as ceti-node: EmbeddingGemma served locally
(llama-server OpenAI-compatible /v1/embeddings, default
127.0.0.1:11435), chunks of curated/daily/session memory stored
with their vectors in SQLite, cosine recall in Python, hybrid
with the existing FTS5 search. Honest degradation: if the embed
server is down, indexing queues and recall falls back to FTS
labelled as such — vectors are never fabricated. A deterministic
hashing embedder exists ONLY for tests/fixtures and is labelled
fixture wherever it is used.
"""
import logging
import hashlib, json, math, os, re, sqlite3, time, urllib.request
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_EMBED_URL = "http://127.0.0.1:11435/v1/embeddings"
MODEL_LABEL = "embeddinggemma (local llama-server)"

def _localhost(url):
    host = (urlparse(url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")

class EmbedUnavailable(Exception):
    pass

def http_embedder(url=None, model="embeddinggemma", timeout=20):
    """Callable(texts)->list[vectors] against a LOCAL embed server.
    Refuses non-localhost endpoints: memory never leaves the laptop."""
    url = url or os.environ.get("CETI_EMBED_URL") or DEFAULT_EMBED_URL
    if not _localhost(url):
        raise ValueError("embed endpoint must be localhost; memory stays on this laptop")
    def embed(texts):
        body = json.dumps({"model": model, "input": list(texts)}).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf8"))
        except Exception as exc:
            raise EmbedUnavailable(f"embed server unavailable at {url}: {exc}") from exc
        rows = sorted(data.get("data") or [], key=lambda r: r.get("index", 0))
        vecs = [r.get("embedding") for r in rows]
        if len(vecs) != len(texts) or not all(isinstance(v, list) and v for v in vecs):
            raise EmbedUnavailable("embed server returned malformed vectors")
        return vecs
    embed.label = MODEL_LABEL
    embed.fixture = False
    return embed

def hashing_embedder(dims=64):
    """Deterministic test embedder. FIXTURE ONLY — labelled everywhere."""
    def embed(texts):
        out = []
        for text in texts:
            vec = [0.0] * dims
            for tok in re.findall(r"[a-z0-9]+", str(text).lower()):
                h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
                vec[h % dims] += 1.0 if h % 2 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out
    embed.label = "hashing fixture embedder (tests only)"
    embed.fixture = True
    return embed

def cosine(a, b):
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0

def chunk_text(text, max_chars=900):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    chunks, cur = [], ""
    for para in paras:
        while len(para) > max_chars:
            if cur: chunks.append(cur); cur = ""
            chunks.append(para[:max_chars]); para = para[max_chars:]
        if len(cur) + len(para) + 2 > max_chars and cur:
            chunks.append(cur); cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur: chunks.append(cur)
    return chunks

class VectorMemory:
    def __init__(self, root, embedder=None):
        self.root = Path(root)
        self.db_path = self.root / "node-state" / "vector-memory.sqlite"
        self.embedder = embedder  # None = try local server lazily

    def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.db_path)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("CREATE TABLE IF NOT EXISTS chunks("
                   "id INTEGER PRIMARY KEY, path TEXT, chunk INTEGER, "
                   "sha256 TEXT, text TEXT, vector TEXT, dims INTEGER, "
                   "model TEXT, fixture INTEGER, indexed_at INTEGER, "
                   "UNIQUE(path, chunk))")
        return db

    def _documents(self):
        docs = []
        curated = self.root / "MEMORY.md"
        if curated.exists(): docs.append(curated)
        for folder in ("memory", "sessions"):
            base = self.root / folder
            if base.exists():
                docs += sorted(p for p in base.rglob("*") if p.is_file()
                               and p.suffix in (".md", ".txt", ".jsonl")
                               and not p.is_symlink())
        return docs

    def _embed(self, texts):
        embedder = self.embedder or http_embedder()
        return embedder, embedder(texts)

    def index(self):
        """Incremental by chunk hash. Embed-down queues honestly."""
        pending = []  # (path, idx, sha, text)
        seen = set()
        with closing(self._connect()) as db:
            existing = {(r[0], r[1]): r[2] for r in
                        db.execute("SELECT path, chunk, sha256 FROM chunks")}
        for path in self._documents():
            rel = str(path.relative_to(self.root))
            text = path.read_text("utf8", "replace")
            for idx, chunk in enumerate(chunk_text(text)):
                seen.add((rel, idx))
                sha = hashlib.sha256(chunk.encode()).hexdigest()
                if existing.get((rel, idx)) != sha:
                    pending.append((rel, idx, sha, chunk))
        removed = 0
        with closing(self._connect()) as db, db:
            for key in existing:
                if key not in seen:
                    db.execute("DELETE FROM chunks WHERE path=? AND chunk=?", key)
                    removed += 1
        if not pending:
            return {"indexed": 0, "queued": 0, "removed": removed,
                    "status": self.status()}
        try:
            embedder, vecs = self._embed([p[3] for p in pending])
        except EmbedUnavailable as exc:
            queue = self.root / "node-state" / "embed-queue.jsonl"
            queue.parent.mkdir(parents=True, exist_ok=True)
            with queue.open("a", encoding="utf8") as fh:
                for rel, idx, sha, chunk in pending:
                    fh.write(json.dumps({"path": rel, "chunk": idx,
                                         "sha256": sha, "text": chunk,
                                         "queued_at": int(time.time())}) + "\n")
            return {"indexed": 0, "queued": len(pending), "removed": removed,
                    "embed": "unavailable — queued, FTS fallback",
                    "detail": str(exc)[:200], "status": self.status()}
        with closing(self._connect()) as db, db:
            for (rel, idx, sha, chunk), vec in zip(pending, vecs):
                db.execute("INSERT OR REPLACE INTO chunks(path,chunk,sha256,"
                           "text,vector,dims,model,fixture,indexed_at) "
                           "VALUES(?,?,?,?,?,?,?,?,?)",
                           (rel, idx, sha, chunk, json.dumps(vec), len(vec),
                            getattr(embedder, "label", "embedder"),
                            1 if getattr(embedder, "fixture", False) else 0,
                            int(time.time())))
        return {"indexed": len(pending), "queued": 0, "removed": removed,
                "embed": getattr(embedder, "label", "embedder"),
                "fixture": bool(getattr(embedder, "fixture", False)),
                "status": self.status()}

    def status(self):
        if not self.db_path.exists():
            return {"chunks": 0, "dims": 0, "model": None, "fixture": False,
                    "label": "vector memory empty — index to build it"}
        with closing(self._connect()) as db:
            row = db.execute("SELECT COUNT(*), MAX(dims), MAX(model), "
                             "MAX(fixture) FROM chunks").fetchone()
        chunks, dims, model, fixture = row or (0, 0, None, 0)
        return {"chunks": chunks or 0, "dims": dims or 0, "model": model,
                "fixture": bool(fixture),
                "label": (f"vector memory: {chunks} chunks · {dims}d · {model}"
                          + (" [fixture]" if fixture else "")
                          if chunks else "vector memory empty — index to build it")}

    def search(self, query, limit=8):
        """Cosine recall. Raises EmbedUnavailable if server down or
        store empty — caller falls back to FTS and labels it."""
        want = max(1, min(int(limit), 50))
        with closing(self._connect()) as db:
            rows = db.execute("SELECT path, chunk, text, vector, fixture "
                              "FROM chunks").fetchall()
        if not rows:
            raise EmbedUnavailable("vector store empty")
        embedder, vecs = self._embed([str(query)])
        qvec = vecs[0]
        scored = []
        for path, idx, text, raw, fixture in rows:
            vec = json.loads(raw)
            scored.append({"path": path, "chunk": idx,
                           "snippet": text[:220].replace("\n", " "),
                           "score": round(cosine(qvec, vec), 4),
                           "fixture": bool(fixture),
                           "trusted": path == "MEMORY.md" or path.startswith("memory/")})
        scored.sort(key=lambda r: -r["score"])
        return scored[:want]

def hybrid_recall(root, query, limit=8, embedder=None):
    """Vector first, FTS fallback — mode always labelled."""
    vm = VectorMemory(root, embedder=embedder)
    try:
        hits = vm.search(query, limit=limit)
        return {"mode": "vector", "label": vm.status()["label"],
                "matches": hits, "vector_status": vm.status()}
    except Exception as exc:
        from .memory_search import MemorySearch
        ms = MemorySearch(root)
        try:
            hits = ms.search(query, limit=limit)
        except Exception:
            logging.getLogger(__name__).warning("Keyword memory unavailable")
            return {"mode": "fts-fallback", "label": "Vector and keyword recall unavailable",
                    "matches": [], "vector_status": vm.status()}
        return {"mode": "fts-fallback",
                "label": f"vector unavailable ({type(exc).__name__}) — keyword recall",
                "matches": hits, "vector_status": vm.status()}
