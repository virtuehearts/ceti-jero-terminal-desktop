"""Neon conditional-hold fixes: drawer, labels, spacing, fixture."""
import pathlib
import unittest

from node import command_center
from tools.capture_fixture import fixture_state

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text("utf8")
CAPTURE = (ROOT / "tools" / "capture_fixture.py").read_text("utf8")
CHECK = (ROOT / "tools" / "check_morning_ui.py").read_text("utf8")


class NeonHold(unittest.TestCase):
    def test_quick_create_closed_details_drawer(self):
        self.assertIn(
            '<details class="cc-remote morning-drawer" id="ccCreate">'
            "<summary>CREATE // QUICK-CREATE WORKBENCH — tap to open"
            "</summary>", HTML)
        self.assertNotIn('<details class="cc-remote morning-drawer" '
                         'id="ccCreate" open', HTML)
        # IDs/handlers preserved inside the drawer.
        for ident in ('id="createKind"', 'id="createText"',
                      'id="createSend"', 'id="createOut"'):
            self.assertIn(ident, HTML)
        self.assertIn('$("createSend")', HTML)
        # Draft chip opens the drawer before focusing the form.
        self.assertIn('if (target === "createText") $("ccCreate").open = true;',
                      HTML)
        self.assertIn("desktop drawers above fold", CHECK)
        self.assertIn("#opsDrawer > summary", CHECK)

    def test_model_pill_aligned_with_dropdown(self):
        self.assertIn("Local (this laptop) · Qwen3.5-9B (heretic)", HTML)
        state = fixture_state()
        self.assertIn("Qwen3.5-9B (heretic)", state["model_label"])
        self.assertNotIn("heretic-9b", state["model_label"])
        pill = state["plain_status_pills"][0]["label"]
        self.assertIn("Qwen3.5-9B (heretic)", pill)
        self.assertNotIn("heretic-9b", pill)
        # Legacy internal-key labels normalize to the same wording.
        legacy = command_center.plain_status_pills(
            {"pending": 0,
             "model_label": "Running locally (heretic-9b · 6 GB)"})
        self.assertIn("Qwen3.5-9B (heretic)", legacy[0]["label"])
        self.assertNotIn("heretic-9b", legacy[0]["label"])
        app = (ROOT / "app.py").read_text("utf8")
        self.assertIn('"heretic-9b": "Qwen3.5-9B (heretic)"', app)

    def test_voice_labels_ready_muted_speaking(self):
        # The v3.2 analyser reports silence independently of the voice controls.
        self.assertIn('id="railAudio">SILENT / FLAT<', HTML)
        self.assertIn('id="heroAudio">SILENT / FLAT<', HTML)
        self.assertNotIn("SILENT", HTML.replace("SILENT / FLAT", ""))
        labels = HTML[HTML.index("const VoiceWave="):HTML.index("function speechLevel(")]
        self.assertNotIn("SILENT", labels)
        self.assertIn('id="railWaveLabel">VOICE · READY<', HTML)
        self.assertIn('id="heroWaveLabel">MYA-03 VOICE — IDLE · READY<', HTML)
        self.assertIn('id="labWaveLabel">MYA-03 VOICE — IDLE · READY<', HTML)
        self.assertIn('"VOICE · MUTED"', HTML)
        self.assertIn('"MYA-03 VOICE — IDLE · MUTED"', HTML)
        self.assertIn('"VOICE · SPEAKING"', HTML)
        self.assertIn("SPEAKING (real playback)", HTML)
        self.assertIn("window.VoiceWave.muted = status.muted;", HTML)
        self.assertIn(".voice-wave .vw-label { position:absolute;", HTML)

    def test_copies_spacing_class(self):
        self.assertIn('<label class="copies-field"', HTML)
        self.assertIn(".copies-field { display:inline-flex; "
                      "align-items:center; gap:8px; }", HTML)

    def test_rail_helper_compact_why_visible(self):
        self.assertIn("#sidebarHelper .helper-card { margin:2px; "
                      "padding:4px 6px; }", HTML)
        self.assertIn("#sidebarHelper .helper-option .why "
                      "{ display:block; margin:0; }", HTML)
        self.assertIn(".helper-card .why, .helper-option .why "
                      "{ display:block; }", HTML)

    def test_capture_harness_extra_shots(self):
        for name in ("01-home-suggestions-why", "11-missions-pause",
                     "12-world-mgpu-credit", "13-home-dec",
                     "14-first-run", "15-voice-muted",
                     "03-studio", "04-test-bench", "08-kaggle-lab"):
            self.assertIn(name, CAPTURE)
        # First-run is real state, not a forced unhide.
        self.assertIn('"identity_status": "missing"', CAPTURE)
        self.assertIn('"voice_on": False', CAPTURE)
        self.assertIn("localStorage.clear()", CAPTURE)
        self.assertIn("first-run banner not visible", CAPTURE)
        self.assertIn("morningHelper", CAPTURE)
        self.assertIn("scrollIntoView", CAPTURE)


if __name__ == "__main__":
    unittest.main()
