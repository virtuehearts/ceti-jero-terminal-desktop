"""0.11.12: Neon audit fixes — dead skill buttons, boot guards, CSP,
innerHTML sink, identity notices, provenance, silent loop, hooks,
null guard, review LIMIT, idle waveform."""
import pathlib
import sqlite3
from contextlib import closing
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app
import core
from node.wa_bridge import WhatsAppBridge

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text("utf8")
APP = (ROOT / "app.py").read_text("utf8")


class TestSkillButtons(unittest.TestCase):
    def test_wired_at_init_not_inside_land(self):
        land = HTML.split("function land(panel)", 1)[1].split(
            "function skillForm", 1)[0]
        self.assertNotIn("skillCreateBtn", land)
        init = HTML.split("function skillForm", 1)[1].split(
            "function renderHome", 1)[0]
        for btn in ("skillCreateBtn", "skillDraftBtn", "skillImportBtn"):
            self.assertIn(f'$("{btn}").onclick', init)


class TestBootGuards(unittest.TestCase):
    def test_import_time_reads_guarded(self):
        self.assertIn("STARTUP_ERRORS", APP)
        self.assertIn("assets.json unreadable", APP)
        self.assertIn("persona.md unreadable", APP)
        self.assertIn("MOSS image model pin missing", APP)
        # no bare next(...) that raises StopIteration at import
        self.assertNotIn("MOSS = next(k for k in ASSETS", APP)

    def test_startup_errors_surface_in_state(self):
        self.assertIn('state["startup_errors"]', APP)


class TestIdentityNotice(unittest.TestCase):
    def test_missing_identity_plain_notice(self):
        with tempfile.TemporaryDirectory() as td:
            fake = SimpleNamespace(home=pathlib.Path(td))
            with patch.object(app, "station", fake):
                with self.assertRaises(ValueError) as cm:
                    app.load_identity()
        msg = str(cm.exception)
        self.assertIn("identity.dat missing or unreadable", msg)
        self.assertIn("Nothing was run unsigned", msg)

    def test_no_station_plain_notice(self):
        with patch.object(app, "station", None):
            with self.assertRaises(ValueError):
                app.signed_dispatch()


class TestCspAndSinks(unittest.TestCase):
    def test_no_unsafe_eval(self):
        self.assertNotIn("unsafe-eval", HTML)
        self.assertIn("default-src 'none'", HTML)

    def test_music_list_no_innerhtml(self):
        self.assertNotIn('$("musicList").innerHTML', HTML)
        self.assertIn("btn.textContent = t.title", HTML)

    def test_active_null_guard(self):
        self.assertIn('active?.closest("#ccPanels .cc-panel")', HTML)

    def test_wave_loop_idle_and_hidden_pause(self):
        self.assertIn("document.hidden", HTML)
        self.assertIn("waveIdleDrawn", HTML)


class TestLoopAndHooks(unittest.TestCase):
    def test_loop_errors_not_swallowed(self):
        self.assertIn("Loop wake beat error", APP)
        self.assertNotIn("str(exc)[:100]", APP)

    def test_public_hooks_only(self):
        self.assertNotIn("bridge._deliver", APP)
        self.assertIn("bridge.deliver(", APP)
        self.assertNotIn("station.vectors.proc", APP)
        self.assertIn("station.vectors.running()", APP)
        self.assertTrue(hasattr(WhatsAppBridge, "deliver"))
        vectors = core.Vectors.__new__(core.Vectors)
        vectors.proc = None
        self.assertFalse(vectors.running())


class TestReviewLimit(unittest.TestCase):
    def test_limit_50_with_total(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = pathlib.Path(td) / "jobs.db"
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, "
                         "kind TEXT, state TEXT, body TEXT, note TEXT, "
                         "repeat INTEGER, attempt TEXT)")
            conn.executemany(
                "INSERT INTO jobs VALUES (?,?,?,?,?,?,?)",
                [(i, "render", "pending", "{}", "", 0, None)
                 for i in range(60)])
            conn.commit()

            class FakeStation:
                def db(self):
                    c = sqlite3.connect(db_path)
                    c.row_factory = sqlite3.Row
                    return closing(c)
            with patch.object(app, "station", FakeStation()):
                out = app.review_list()
            conn.close()
        self.assertEqual(out["total"], 60)
        self.assertEqual(out["shown"], 50)
        self.assertEqual(len(out["rows"]), 50)


class TestRemoteProvenance(unittest.TestCase):
    def test_payload_tags_laptop_signing(self):
        self.assertIn('composed_via="paired-phone-session"', APP)
        self.assertIn('signed_by="laptop-node-identity"', APP)
        self.assertIn('phone_signing="pending-native-build"', APP)


if __name__ == "__main__":
    unittest.main()
