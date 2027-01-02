"""Offline synthetic fixtures only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


class Polish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_verdict(self):
        from test_receipt_triage import receipt_set, write
        from tools import laptop_verdict as v, planner_spotcheck as spot
        def held():
            ok, text = v.verdict(self.root)
            self.assertFalse(ok)
            self.assertIn("completed=0", text)
            return text
        self.assertIn("missing native.json", held())
        receipt_set(self.root)
        data = spot.run()
        path = self.root/"spotcheck.json"
        write(path, data)
        self.assertIn("fixture", held())
        data["mode"] = "real"
        write(path, data)
        self.assertIn("invalid spotcheck", held())
        receipt = self.root/"quality.json"
        row = json.loads(receipt.read_text())
        row["mode"] = "real"
        write(receipt, row)
        held()
        receipt.write_text("{}")
        self.assertIn("checksum mismatch", held())

    def install(self, folder):
        from node.identity import Identity
        from node.ledger import Ledger
        folder.mkdir()
        actor = Identity.load_or_create(folder/"identity.dat")
        Ledger(folder/"node-state/ledger.jsonl").append("fixture", "a"*64, {}, now=1)
        for name, body in {"node/policy.json": json.dumps({"trusted_approvers":{"jero":[actor.node_id]}}),
                           "runtime/desktop.json": '{"mode":"fixture"}',
                           "node-state/schedules.json": "[]"}.items():
            path = folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body)
        return actor

    def test_upgrade(self):
        from tools.upgrade_install import upgrade
        old, new = self.root/"old", self.root/"next"
        self.install(old)
        self.install(new)
        for folder, version in ((old, "0.11.63"), (new, "0.11.64")):
            (folder/"README.md").write_text("Latest packaged release: v"+version)
            (folder/"app.py").write_text(version)
        def snapshot():
            return {p.relative_to(old):p.read_bytes() for p in old.rglob("*") if p.is_file()}
        before = snapshot()
        def fail(stage):
            (stage/"identity.dat").write_bytes(b"damaged")
            raise RuntimeError("startup failed")
        with self.assertRaisesRegex(RuntimeError, "parked"):
            upgrade(old, new, fail)
        self.assertEqual(snapshot(), before)
        upgrade(old, new, lambda stage: (stage/"app.py").read_text()=="0.11.64")
        after = snapshot()
        for name in before:
            if name.name not in ("README.md", "app.py"):
                self.assertEqual(before[name], after[name])
        (new/"README.md").write_text("Latest packaged release: v0.11.63")
        with self.assertRaisesRegex(ValueError, "downgrade"):
            upgrade(old, new, Mock())
