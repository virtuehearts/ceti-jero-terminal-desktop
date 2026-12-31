"""0.11.8: UI images must render standalone, not only via app inlining."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestUiAssets(unittest.TestCase):
    def test_no_uri_placeholders_left(self):
        html = (ROOT / "index.html").read_text("utf8")
        self.assertNotIn("_URI", html)

    def test_referenced_local_images_exist(self):
        html = (ROOT / "index.html").read_text("utf8")
        refs = set(re.findall(r'(?:src="|url\(|")((?:assets|World)/[^")\s]+\.(?:webp|png))', html))
        self.assertGreater(len(refs), 8)
        for rel in sorted(refs):
            self.assertTrue((ROOT / rel).exists(), rel)

    def test_hero_scene_has_src_and_fallback(self):
        html = (ROOT / "index.html").read_text("utf8")
        # Single-literal assets: img carries data-asset, ASSETS map
        # holds the one path app.html() inlines (page-size guard).
        self.assertIn('id="ccScene" data-asset="logoBanner"', html)
        self.assertIn('logoBanner:"World/assets/logo-banner.webp"', html)
        self.assertIn("img-missing", html)
        self.assertIn("assets/heads/mya-neutral.webp", html)

    def test_each_asset_path_appears_once(self):
        # app.html() replaces every literal occurrence with a full
        # base64 data URI; a repeated path duplicates the image in
        # the desktop page (presence v3.2 pushed it past the size
        # guard in test_desktop). References go through ASSETS /
        # data-asset / CSS vars, one literal per asset.
        html = (ROOT / "index.html").read_text("utf8")
        refs = re.findall(r'((?:assets|World)/[^")\s]+\.(?:webp|png))', html)
        dupes = sorted({r for r in refs if refs.count(r) > 1})
        self.assertEqual(dupes, [])

    def test_app_inlines_every_referenced_asset(self):
        app = (ROOT / "app.py").read_text("utf8")
        html = (ROOT / "index.html").read_text("utf8")
        refs = set(re.findall(r'((?:assets|World)/[^")\s]+\.(?:webp|png))', html))
        refs.add("mya-mirror.webp")
        for rel in sorted(refs):
            self.assertIn(rel, app, rel)


if __name__ == "__main__":
    unittest.main()
