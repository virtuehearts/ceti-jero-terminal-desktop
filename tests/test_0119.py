"""0.11.9: Grok UI audit wins — narrow layout, first run, presence."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text("utf8")


class TestNarrowLayout(unittest.TestCase):
    def test_touch_targets_44px_at_390(self):
        self.assertIn("min-height:44px", HTML)
        self.assertIn("#nav button, #strip button", HTML)

    def test_comparison_table_no_forced_overflow(self):
        narrow = HTML.split("0.11.9 Grok UI audit", 1)[1]
        self.assertIn("#comparisonRows table { min-width:0", narrow)
        self.assertIn("overflow-x:clip", narrow)

    def test_head_not_clipped_at_narrow(self):
        narrow = HTML.split("0.11.9 Grok UI audit", 1)[1]
        self.assertIn(".cc-mya-head { right:0 }", narrow)


class TestFirstRun(unittest.TestCase):
    def test_banner_plain_copy(self):
        for text in ("FIRST RUN", "WebView2", "Install Voice.cmd",
                     "identity.dat", "First chat", "First render",
                     "nothing protected runs without your tap"):
            self.assertIn(text, HTML)

    def test_banner_hides_when_ready(self):
        self.assertIn('cc.identity_status === "present"', HTML)
        self.assertIn("fr.hidden = !!ready", HTML)


class TestPresenceCoherence(unittest.TestCase):
    def test_speaking_only_from_real_playback(self):
        # speaking set on the media 'playing' event, cleared on finish;
        # waveform sample is null unless speaking with a real analyser.
        self.assertIn('el.addEventListener("playing"', HTML)
        self.assertIn("this.speaking=true", HTML)
        self.assertIn("if(!this.analyser||!this.speaking)return null", HTML)
        self.assertIn("IDLE · SILENT", HTML)

    def test_presence_priority_alert_speaking_thinking(self):
        self.assertIn('ccState.pending?"alert":VoiceWave.speaking?"speaking"',
                      HTML)
        self.assertIn('ccState.running?"thinking":"idle"', HTML)

    def test_music_never_forces_speaking(self):
        # music ducks under voice; no path sets VoiceWave.speaking
        self.assertEqual(HTML.count("VoiceWave.speaking="), 0)
        self.assertIn("ducked under voice", HTML)

    def test_reduced_motion_respected(self):
        self.assertIn("prefers-reduced-motion:reduce", HTML)


if __name__ == "__main__":
    unittest.main()
