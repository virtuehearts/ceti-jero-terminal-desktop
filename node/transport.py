"""Repo-directory transport v1: jobs/proposals, jobs/decisions,
jobs/results. The laptop polls (git pull); no inbound ports. Envelopes
are transport-agnostic, so a relay can replace this later without
changing the signed formats.
"""

import json
import os
import tempfile
from pathlib import Path

DIRS = ("proposals", "decisions", "results")


class RepoTransport:
    def __init__(self, root):
        self.root = Path(root)
        for name in DIRS:
            (self.root / "jobs" / name).mkdir(parents=True, exist_ok=True)

    def _write(self, kind, key, obj):
        path = self.root / "jobs" / kind / f"{key}.json"
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write((json.dumps(obj, indent=2, sort_keys=True) + "\n").encode())
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
        return path

    def _read_all(self, kind):
        out = []
        for path in sorted((self.root / "jobs" / kind).glob("*.json")):
            try:
                out.append(json.loads(path.read_text("utf-8")))
            except (ValueError, OSError):
                continue
        return out

    def put_proposal(self, envelope):
        return self._write("proposals", envelope["envelope_hash"], envelope)

    def put_decision(self, decision):
        return self._write("decisions", decision["decision_hash"], decision)

    def put_result(self, result):
        return self._write("results", result["result_hash"], result)

    def proposals(self):
        return self._read_all("proposals")

    def decisions(self):
        return self._read_all("decisions")

    def results(self):
        return self._read_all("results")

    def decision_for(self, envelope_hash):
        matches = [d for d in self.decisions() if d.get("envelope_hash") == envelope_hash]
        if not matches:
            return None
        return max(matches, key=lambda d: d.get("decided_at", 0))

    def result_for(self, envelope_hash):
        matches = [r for r in self.results() if r.get("envelope_hash") == envelope_hash]
        return matches[-1] if matches else None

    def pending(self):
        """Proposals with no terminal live result yet. Dry-run
        receipts (status dry-run, or legacy done+dry_run detail) do
        not consume a job (Astra #4)."""
        done = {r.get("envelope_hash") for r in self.results()
                if r.get("status") in ("done", "failed", "rejected")
                and not (r.get("detail") or {}).get("dry_run")}
        return [p for p in self.proposals() if p.get("envelope_hash") not in done]
