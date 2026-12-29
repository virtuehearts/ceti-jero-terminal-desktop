"""SysOp first-run: ask name, persist, greet, change."""

import tempfile
import unittest
from pathlib import Path

from node import command_center as cc
from node import sysop

ROOT = Path(__file__).resolve().parent.parent


class SysopTests(unittest.TestCase):
    def test_first_run_needs_name(self):
        with tempfile.TemporaryDirectory() as d:
            profile = sysop.load_sysop(d)
            self.assertTrue(profile["needs_name"])
            self.assertEqual(profile["name"], "SYSOP")

    def test_name_persists_and_changes(self):
        with tempfile.TemporaryDirectory() as d:
            saved = sysop.save_sysop(d, "Jero")
            self.assertEqual(saved["name"], "Jero")
            self.assertFalse(sysop.load_sysop(d)["needs_name"])
            self.assertEqual(sysop.load_sysop(d)["name"], "Jero")
            sysop.save_sysop(d, "High Commander"[:12])
            self.assertEqual(sysop.load_sysop(d)["name"],
                             "High Command")
            self.assertTrue((Path(d) / "node-state"
                             / "sysop.json").exists())

    def test_skip_keeps_default(self):
        with tempfile.TemporaryDirectory() as d:
            saved = sysop.save_sysop(d, skip=True)
            self.assertEqual(saved["name"], "SYSOP")
            self.assertFalse(sysop.load_sysop(d)["needs_name"])

    def test_validation(self):
        for bad in ("", "x", "a" * 13, "Jero!", "<script>", "-abc"):
            with self.assertRaises(ValueError):
                sysop.validate_name(bad)
        self.assertEqual(sysop.validate_name("  Jero  K "), "Jero K")

    def test_greeting_and_deck_use_name(self):
        self.assertIn("SysOp Jero", cc.greeting(hour=9, name="Jero"))
        self.assertIn("SysOp SYSOP", cc.greeting(hour=9))
        state = {"sysop_name": "Jero", "pending": 0, "queued": 0,
                 "running": 0, "identity_status": "present",
                 "node_id": "hubabc", "fingerprint": "AB12",
                 "ledger_ok": True, "ledger_height": 1}
        self.assertIn("SysOp Jero",
                      "\n".join(cc.briefing_lines(state)))
        page = cc.render_page(state)
        self.assertIn("SYSOP JERO", page)

    def test_ui_prompt_present(self):
        html = (ROOT / "index.html").read_text("utf8")
        self.assertIn("ENTER SYSOP NAME", html)
        self.assertIn("sysopSet", html)
        self.assertIn("sysopChip", html)


if __name__ == "__main__":
    unittest.main()
