"""Neon final UI verification fixes (0.11.28)."""
import pathlib
import unittest

from node import command_center, helper
from node.remote import PairingAuth

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text("utf8")


class NeonFinal(unittest.TestCase):
    def test_desktop_status_single_row(self):
        self.assertIn("#plainStatus { display:flex; flex-wrap:nowrap;", HTML)
        self.assertIn("#plainStatus .status-pill { min-height:36px;", HTML)
        self.assertNotIn("min-height:calc(100vh - 150px)", HTML)
        self.assertIn('<details class="ops-drawer" id="ccCreate">', HTML)

    def test_pills_theme_vars_and_honest_levels(self):
        self.assertIn("background:var(--jt-screen", HTML)
        self.assertIn("border-color:var(--jt-key-lit", HTML)
        self.assertNotIn("#plainStatus .status-pill[data-level=\"muted\"] { opacity", HTML)
        pills = command_center.plain_status_pills({})
        self.assertEqual(pills[0]["level"], "muted")   # not loaded yet
        self.assertEqual(pills[3]["level"], "muted")   # pending unknown
        pills = command_center.plain_status_pills(
            {"pending": 0, "model_label": "Model: This laptop · Qwen3.5-9B"})
        self.assertEqual(pills[0]["level"], "ok")
        self.assertEqual(pills[3]["level"], "ok")
        self.assertIn('data-target="tasks">Waiting on you: connecting', HTML)
        self.assertIn('querySelectorAll("#plainStatus .status-pill[data-target]")', HTML)

    def test_why_visible_and_single_portrait_first_paint(self):
        self.assertNotIn(".helper-card .why { display:none }", HTML)
        self.assertIn('<body data-theme="sun" data-tab="home">', HTML)

    def test_voice_mute_sync_and_rollback(self):
        self.assertIn('<div class="row"><button id="muteVoice"', HTML)
        self.assertIn("mv.disabled = !cc.voice_on", HTML)
        self.assertIn("catch (e)", HTML)
        self.assertIn("btn.dataset.muted = was", HTML)

    def test_first_run_real_state_and_boot_hide(self):
        self.assertIn('$("frModel").textContent = cc.model_label', HTML)
        self.assertIn("Boot wiring (Neon)", HTML)
        self.assertIn("cc.voice_on && cc.model_label", HTML)

    def test_pluralization_and_pairing_ttl(self):
        self.assertNotIn("(s)", (ROOT / "node/helper.py").read_text())
        self.assertNotIn("(s)", (ROOT / "node/command_center.py").read_text())
        chips = helper.suggestions_for(
            {"promotions_pending": 1, "running": 1, "queued": 2}, "home")
        text = " ".join(c["label"] + c["why"] for c in chips)
        self.assertIn("1 suggestion waiting", text)
        self.assertEqual(PairingAuth().code_ttl, 300)  # "5 min" copy is true

    def test_home_artwork_credit(self):
        self.assertGreaterEqual(
            HTML.count("Artwork produced with a custom model via MGPU"), 3)


if __name__ == "__main__":
    unittest.main()

class NeonFinal2(unittest.TestCase):
    def test_stray_paren_and_false_green(self):
        pills = command_center.plain_status_pills(
            {"model_label": "Running locally (heretic-9b · 6 GB) [fixture]",
             "pending": None})
        self.assertNotIn("GB)", pills[0]["label"])
        self.assertEqual(pills[3]["level"], "muted")

    def test_localstorage_guarded(self):
        self.assertEqual(HTML.count("localStorage."), 2)  # lsGet/lsSet only
        self.assertIn("const lsGet", HTML)

    def test_missions_queues_distinct(self):
        self.assertIn("Pause research queue after current", HTML)
        self.assertIn("Pause mission queue after task", HTML)
        self.assertIn("Mission queue paused — Run queue to resume", HTML)

    def test_f_labels(self):
        self.assertIn('"strip-label"', HTML)
        self.assertIn('aria-keyshortcuts', HTML)
