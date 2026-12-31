import unittest
from tools.first_run_proof import check_dom


class Proof(unittest.TestCase):
    def test_missing_signals_cannot_pass(self):
        for field in ("edge", "home", "portrait"):
            for bad in [False, None, 1, "true"]:
                with self.assertRaises(RuntimeError):
                    check_dom(dict(edge=True, home=True, portrait=True) | {field: bad})

    def test_allowlist(self):
        self.assertEqual(check_dom(dict(edge=True, home=True, portrait=True, extra="omit")),
                         dict(engine="WebView2", home=True, portrait_loaded=True))

    def test_large_document(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from urllib.request import urlopen
        import app
        from tools import first_run_proof
        page = app.html()

        def create(title, **kwargs):
            self.assertNotIn("html", list(kwargs))
            with urlopen(kwargs["url"]) as stream:
                self.assertEqual(stream.read().decode(), page)
            return SimpleNamespace(run_js=lambda _: kwargs["js_api"].report(
                                       dict(edge=True, home=True, portrait=True)),
                                   destroy=lambda: None)
        fake = SimpleNamespace(create_window=create, start=lambda inspect, **kw: inspect())
        with patch.dict("sys.modules", webview=fake):
            self.assertTrue(first_run_proof.probe()["portrait_loaded"])

    def test_security_policy(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        self.assertNotIn("unsafe-eval", (root / "index.html").read_text("utf8"))
        self.assertNotIn("wait_for_function(", (root / "tools/capture_local_chat.py").read_text("utf8"))

    def test_windows_timezone(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for path in ("requirements.txt", ".github/workflows/desktop-pr.yml"):
            self.assertIn("tzdata==", (root / path).read_text("utf8"))
