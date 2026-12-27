"""0.11.21 Mya active helper suggestions."""
import pathlib
import unittest

from node import helper

ROOT = pathlib.Path(__file__).resolve().parents[1]
QUIET = {"pending": 0, "queued": 0, "running": 0, "ledger_ok": True,
         "identity_status": "present", "heartbeat_stale": False,
         "gallery_images": 3, "gallery_sidecars": 3,
         "links": {"whatsapp": "paired"}}


class HelperTests(unittest.TestCase):
    def test_every_screen_gets_two_or_three(self):
        for screen, chips in helper.all_screens(QUIET).items():
            self.assertIn(len(chips), (2, 3), screen)
            for chip in chips:
                self.assertTrue(chip["why"])
                self.assertIn(chip["action"], ("nav", "propose"))

    def test_approvals_first_everywhere(self):
        state = dict(QUIET, pending=2)
        for screen in helper.SCREENS:
            self.assertEqual(
                helper.suggestions_for(state, screen)[0]["id"],
                "approvals", screen)

    def test_proposals_never_protected_kinds(self):
        for chips in helper.all_screens(QUIET).values():
            for chip in chips:
                if chip["action"] == "propose":
                    self.assertIn(chip["propose"]["kind"],
                                  ("render_batch", "story_chapter",
                                   "research"))
                    self.assertIn("tiers still decide", chip["note"])

    def test_dismissed_and_unknown_state(self):
        chips = helper.suggestions_for(QUIET, "home",
                                       dismissed=("render",))
        self.assertNotIn("render", [c["id"] for c in chips])
        self.assertGreaterEqual(
            len(helper.suggestions_for({}, "home")), 2)
        self.assertGreaterEqual(
            len(helper.suggestions_for(None, "canvas")), 2)

    def test_ui_wired(self):
        html = (ROOT / "index.html").read_text("utf8")
        for marker in ("helperCard", "MYA SUGGESTS", "helperSnooze",
                       "helperDismissed", "quickCreate"):
            self.assertIn(marker, html)
        app = (ROOT / "app.py").read_text("utf8")
        self.assertIn('state["helper"] = helper.all_screens(state)',
                      app)


if __name__ == "__main__":
    unittest.main()
