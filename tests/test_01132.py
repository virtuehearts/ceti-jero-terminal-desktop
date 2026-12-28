import pathlib, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")

class NeonLivingHud(unittest.TestCase):
    def test_living_hud(self):
        for s in ["hud-breathe", "hud-blink", "--gaze-x", "--voice-level",
                  "pointermove", "prefers-reduced-motion", "hud-glow"]:
            self.assertIn(s, HTML)
        # speaking level only from real analyser state
        self.assertIn("VoiceWave.level", HTML)
    def test_neon_ui(self):
        for s in ["PROPOSAL ONLY", "Approve on desktop only",
                  "FIXTURE DATA", "setupReopen", "frRecheck",
                  "Desktop full vs Android lite"]:
            self.assertIn(s, HTML)
        # proposal badge never green-styled
        self.assertNotIn('.helper-badge[data-kind="PROPOSE"] { color:#8ff4c3', HTML)
    def test_readme_swaps(self):
        for s in ["Get-FileHash", "Download anyway", "25 GB free disk",
                  "fixture data", "Suggestions propose; you approve",
                  "WhatsApp never signs protected", "0 is not failures",
                  "Living HUD"]:
            self.assertIn(s, README)
if __name__ == "__main__":
    unittest.main()
