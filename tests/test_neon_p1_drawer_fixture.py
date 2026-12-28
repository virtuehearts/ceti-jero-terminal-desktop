"""Neon P1 (2026-12-28): drawer clipping, pill wrap, fixture green.

Neon graded shot-01-home-1366: the Operations drawer summary sat
clipped flush against the main pane's bottom edge, the model pill
wrapped to 3 lines, and fixture-profile chrome (model pill border,
voice READY label, status dot) wore live-verified green. Fixes:
wider model-pill column, fixture-tagged pills never earn "ok", and
body[data-fixture="1"] recolors voice/status accents cyan/amber.
"""
import os
import unittest

from node import command_center as cc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pills(**over):
    state = {"pending": 1, "links": {"whatsapp": "not paired"},
             "model_label": "Model: This laptop · Qwen3.5-9B (heretic)"
                            " · RTX 3060 · 6 GB [fixture]",
             "vault_label": "Cloud keys: laptop only [fixture]"}
    state.update(over)
    return cc.plain_status_pills(state)


class FixturePillsNeverGreen(unittest.TestCase):
    def test_fixture_model_and_vault_are_muted_not_ok(self):
        got = pills()
        self.assertEqual(got[0]["level"], "muted")
        self.assertEqual(got[1]["level"], "muted")

    def test_live_model_and_vault_still_ok(self):
        got = pills(model_label="Model: This laptop · Qwen3.5-9B (heretic)"
                                " · RTX 3060 · 6 GB",
                    vault_label="Cloud keys: laptop only")
        self.assertEqual(got[0]["level"], "ok")
        self.assertEqual(got[1]["level"], "ok")

    def test_fixture_cloud_warn_stays_warn(self):
        got = pills(model_label="Model: Cloud · somewhere [fixture]")
        self.assertEqual(got[0]["level"], "warn")


class IndexFixtureChrome(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()

    def test_model_pill_column_wider(self):
        self.assertIn("grid-template-columns:minmax(0,1.7fr)", self.html)

    def test_ops_drawer_bottom_clearance(self):
        self.assertIn("#opsDrawer { margin-bottom:12px; }", self.html)

    def test_fixture_accents_not_green(self):
        for needle in ('body[data-fixture="1"] .cc-vox.on',
                       'body[data-fixture="1"] .voice-wave .vw-label',
                       'body[data-fixture="1"] .dot',
                       'body[data-fixture="1"] #plainStatus '
                       '.status-pill[data-level="ok"]'):
            self.assertIn(needle, self.html)

    def test_fixture_flag_wired(self):
        self.assertIn('document.body.dataset.fixture = fx ? "1" : "0"',
                      self.html)
        self.assertIn('document.body.dataset.fixture="1"', self.html)
        self.assertIn('document.body.dataset.fixture="0"', self.html)
        # JS guard mirrors the backend rule.
        self.assertIn('level === "ok" && /\\[fixture\\]/i', self.html)


if __name__ == "__main__":
    unittest.main()
