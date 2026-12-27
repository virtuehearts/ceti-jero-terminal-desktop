"""Curated memory and recent notes share a finite character budget."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from node.memory_search import MemorySearch


class Snapshot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.daily = self.root / "memory"
        self.daily.mkdir()
        self.curated = self.root / "MEMORY.md"
        self.search = MemorySearch(self.root)

    def test_desktop_snapshot_includes_latest_two_days(self):
        self.curated.write_text("curated " * 800)
        for day in (10, 11, 12):
            (self.daily / f"2026-12-{day}.md").write_text("x"*9000 + f" end-{day}")
        (self.daily / "promotion-suggestions.md").write_text("- unreviewed")
        with patch.object(app, "NODE_ROOT", self.root):
            snap = app.memory_search("curated")["snapshot"]
        self.assertTrue(snap["truncated"])
        self.assertEqual(2200, snap["chars"])
        self.assertTrue(snap["text"].startswith("curated"))
        self.assertNotIn("end-10", snap["text"])
        self.assertNotIn("unreviewed", snap["text"])
        self.assertIn("end-11", snap["text"])
        self.assertTrue(snap["text"].endswith("end-12"))

    def test_tiny_limits(self):
        self.curated.write_text("hello")
        (self.daily / "2026-12-21.md").write_text("today")
        for n in range(13):
            snap = self.search.snapshot(n)
            self.assertLessEqual(snap["chars"], n)
            self.assertEqual(snap["chars"], len(snap["text"]))
        with self.assertRaises(ValueError):
            self.search.snapshot(-1)

    def test_daily_uses_spare_capacity_and_preserves_unicode(self):
        self.curated.write_text("hi")
        (self.daily / "2026-12-24.md").write_text("雪"*8000 + "🌲", encoding="utf8")
        with patch.object(Path, "read_text", side_effect=AssertionError("unbounded read")):
            s = self.search.snapshot(64)
        self.assertEqual(s["text"], "hi\n" + "雪"*60 + "🌲")

    def test_empty_and_exact_fit(self):
        self.assertEqual(self.search.snapshot()["chars"], 0)
        self.curated.write_text("notes")
        s = self.search.snapshot(5)
        self.assertFalse(s["truncated"])
        self.assertEqual(s["text"], "notes")

    def test_excludes_unreviewed_and_undated_files(self):
        (self.daily / "promotion-suggestions.md").write_text("pending")
        (self.daily / "draft.md").write_text("draft")
        self.assertEqual(self.search.snapshot()["text"], "")
