"""0.11.40 Neon README fixes: stale status, version strings, hierarchy."""
import pathlib, unittest
README = pathlib.Path(__file__).resolve().parents[1] / "README.md"

class NeonReadme(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.text = README.read_text(encoding="utf-8")
    def test_no_stale_honest_status(self):
        self.assertNotIn("0.4 preview. The desktop app is the 0.3 build", self.text)
        self.assertEqual(self.text.count("## Honest status"), 1)  # /roadmap only
    def test_screenshot_version_strings_aligned(self):
        self.assertIn("0.11.45 fixture capture set", self.text)
        self.assertNotIn("0.11.35 fixture capture set", self.text)
        self.assertNotIn("0.11.36 UI with labelled fixture data", self.text)
    def test_install_before_10pm_goal(self):
        self.assertLess(self.text.index("## Download"), self.text.index("## Install on Windows"))
        self.assertLess(self.text.index("## Install on Windows"), self.text.index("## 10pm completion goal"))
    def test_webview2_tip(self):
        self.assertIn("Evergreen Bootstrapper", self.text)
        self.assertIn("Evergreen Standalone", self.text)
        self.assertIn("not the developer Fixed Version", self.text)

if __name__ == "__main__": unittest.main()
