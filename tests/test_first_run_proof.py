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
