"""0.11.24 UI polish + Neon morning spec: plain words, pluralization, target sizes."""
import os, unittest
from node import command_center as cc
from node import presence
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class UiPolish(unittest.TestCase):
    def test_briefing_pluralizes(self):
        text = "\n".join(cc.briefing_lines(
            {"pending": 1, "running": 1, "queued": 2}))
        self.assertIn("1 job waiting on a decision", text)
        self.assertIn("1 job running now", text)
        self.assertIn("2 jobs queued", text)
        self.assertNotIn("(s)", text)
    def test_plain_status_approvals_wording(self):
        base = {"links": {}}
        self.assertEqual(cc.plain_status({**base, "pending": 0})[3],
                         "No approvals waiting for you")
        self.assertEqual(cc.plain_status({**base, "pending": 1})[3],
                         "1 approval waiting for you")
        self.assertEqual(cc.plain_status({**base, "pending": 3})[3],
                         "3 approvals waiting for you")
        self.assertIn("unknown", cc.plain_status(base)[3])
    def test_presence_pluralizes(self):
        self.assertEqual(presence.presence_state({"pending": 1})["label"],
                         "1 approval waiting")
    def test_css_targets_and_grid(self):
        html = open(os.path.join(ROOT, "index.html")).read()
        self.assertIn("#plainStatus { display:grid", html)
        self.assertIn("min-height:36px", html)
        self.assertIn("min-height:44px", html)
        self.assertNotIn("approval(s)", html)
        self.assertIn('" " + short[id], "strip-label"', html)
class MorningSpec(unittest.TestCase):
    def test_single_portrait_and_mobile_chrome(self):
        html = open(os.path.join(ROOT, "index.html")).read()
        self.assertIn('body[data-tab="home"] #presenceRail .cc-mya-head', html)
        # PR #27 supersedes mobile rail-only: rail hidden on home,
        # hero portrait is the one visible Mya at every width.
        self.assertIn('body[data-screen="home"] #presenceRail', html)
        self.assertIn('#strip { display:none; }', html)
        self.assertIn('document.body.dataset.tab = id;', html)
    def test_per_panel_fixes(self):
        html = open(os.path.join(ROOT, "index.html")).read()
        for s in ["Open Jero Terminal RPG (browser)", "Skills & Desk",
                  "Kaggle Lab", "WhatsApp never signs protected work",
                  "session only, or save in vault", "#copies { width:90px; }"]:
            self.assertIn(s, html)
        self.assertGreaterEqual(html.count(
            "Artwork produced with a custom model via MGPU"), 3)
if __name__ == "__main__":
    unittest.main()
