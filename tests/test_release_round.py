"""Release-round checks (Grok): packaging exclusions, honest
numbers/axes, credits, owed limits. Adapted from Grok's fixture
test — counts are checked for presence, not pinned, so a version
bump cannot silently stale this file."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

class ReleaseRound(unittest.TestCase):
    def test_packaging_excludes_identity_and_sessions(self):
        text = (ROOT / "tools/package_release.py").read_text()
        for needle in ("identity.dat", "whatsapp-session", ".env"):
            self.assertIn(needle, text)

    def test_readme_numbers_and_axes(self):
        text = (ROOT / "README.md").read_text()
        self.assertRegex(text, r"\d+ passed")
        self.assertIn("0 unsafe", text)

    def test_changelog_credits_all_lanes(self):
        text = (ROOT / "CHANGELOG.md").read_text()
        for name in ("Astra", "Grok", "Neon"):
            self.assertIn(name, text)

    def test_rc_states_owed_and_fixture(self):
        text = (ROOT / "RELEASE-CANDIDATE.md").read_text().lower()
        self.assertIn("owed", text)
        self.assertIn("fixture", text)
        self.assertIn("known limits", text)

    def test_laptop_sheet_plain(self):
        text = (ROOT / "LAPTOP-FIRST-RUN.md").read_text()
        self.assertIn("identity.dat", text)
        self.assertIn("never signs", text)

if __name__ == "__main__":
    unittest.main()
