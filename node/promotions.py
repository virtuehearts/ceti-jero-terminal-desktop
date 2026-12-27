"""Human-promoted memory review queue (0.11.20, Grok build 6).

Suggestions land in node-state/promotions/ tagged by source.
Untrusted sources (WhatsApp, web, skill-import, research, peer,
remote) can only suggest — never write curated memory. Only Jero
approves; approval appends to MEMORY.md. No auto-promotion.
"""
import hashlib
import json
import time
from pathlib import Path

from . import trust


class PromotionQueue:
    def __init__(self, root):
        self.root = Path(root)
        self.dir = self.root / "node-state" / "promotions"

    def _path(self, pid):
        if not pid or any(c not in "0123456789abcdef" for c in pid):
            raise ValueError("bad promotion id")
        return self.dir / f"{pid}.json"

    def suggest(self, text, source="desktop", now=None):
        text = str(text or "").strip()
        if not text:
            raise ValueError("empty suggestion")
        if len(text) > 2000:
            raise ValueError("suggestion too long")
        tagged = trust.tag(source)
        pid = hashlib.sha256(
            f"{tagged['source']}\0{text}".encode()).hexdigest()[:16]
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(pid)
        if path.exists():
            return {"id": pid, "state": "review", "duplicate": True}
        record = {"id": pid, "text": text, "source": tagged["source"],
                  "trusted": tagged["trusted"],
                  "state": "review",
                  "created_at": int(now or time.time())}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, sort_keys=True), "utf8")
        tmp.replace(path)
        return {"id": pid, "state": "review",
                "trusted": tagged["trusted"],
                "curated": False}

    def list(self):
        if not self.dir.exists():
            return []
        out = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                out.append(json.loads(path.read_text("utf8")))
            except (OSError, ValueError):
                continue
        return out

    def approve(self, pid, approver="jero"):
        if approver != "jero":
            raise ValueError("promotion is Jero-reviewed, owner only")
        path = self._path(pid)
        record = json.loads(path.read_text("utf8"))
        if record.get("state") != "review":
            raise ValueError("not in review")
        curated = self.root / "MEMORY.md"
        with curated.open("a", encoding="utf8") as fh:
            fh.write(f"\n- {record['text']}\n")
        record["state"] = "approved"
        path.write_text(json.dumps(record, sort_keys=True), "utf8")
        return {"id": pid, "state": "approved", "curated": True}

    def reject(self, pid, approver="jero"):
        if approver != "jero":
            raise ValueError("promotion is Jero-reviewed, owner only")
        path = self._path(pid)
        record = json.loads(path.read_text("utf8"))
        record["state"] = "rejected"
        path.write_text(json.dumps(record, sort_keys=True), "utf8")
        return {"id": pid, "state": "rejected", "curated": False}
