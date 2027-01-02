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
