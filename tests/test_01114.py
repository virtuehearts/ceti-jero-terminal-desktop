"""0.11.14: fixture capture must render the real desktop page.

The old out-of-repo harness did *_URI token replacement (dead since
0.11.8) and served from /tmp, so relative assets 404'd and the
0.11.13 screenshots shipped with a blank portrait. The harness now
lives in tools/, renders app.html() verbatim, and fails loud on any
broken visible image.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestCaptureHarness(unittest.TestCase):
    def test_harness_renders_app_html_verbatim(self):
        src = (ROOT / "tools" / "capture_fixture.py").read_text("utf8")
        self.assertIn("app.html()", src)
        # No dead token replacement, no serving a stray /tmp copy.
        self.assertNotIn("_URI\"", src)
        self.assertNotIn('directory="/tmp"', src)
        self.assertNotIn("preview-fixture.html", src)

    def test_harness_fails_loud_on_broken_images(self):
        src = (ROOT / "tools" / "capture_fixture.py").read_text("utf8")
        self.assertIn("naturalWidth", src)
        self.assertIn("ccPortrait", src)
        self.assertIn("return 1", src)

    def test_app_html_inlines_every_asset(self):
        import app

        page = app.html()
        leftover = set(re.findall(
            r'(?:assets|World)/[^")\s]+\.(?:webp|png)', page))
        self.assertEqual(leftover, set())
        self.assertIn('id="ccPortrait"', page)
        self.assertGreater(page.count("data:image"), 8)


if __name__ == "__main__":
    unittest.main()
