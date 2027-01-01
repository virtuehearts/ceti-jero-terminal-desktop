"""0.11.9: Grok UI audit wins — narrow layout, first run, presence."""
import pathlib
import subprocess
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
        for text in ("START HERE", "Install Voice.cmd",
                     "identity.dat", "First step",
                     "Nothing protected runs without your tap"):
            self.assertIn(text, HTML)

    def test_banner_hides_when_ready(self):
        self.assertIn('cc.identity_status === "present"', HTML)
        self.assertIn("fr.hidden = dismissed || !!ready", HTML)


class TestPresenceCoherence(unittest.TestCase):
    def test_speaking_only_from_real_playback(self):
        # speaking set on the media 'playing' event, cleared on finish;
        # waveform sample is null unless speaking with a real analyser.
        self.assertIn('el.addEventListener("playing"', HTML)
        self.assertIn("this.speaking=true", HTML)
        self.assertIn("if(!this.analyser||!this.speaking)return null", HTML)
        self.assertIn("IDLE · READY", HTML)

    def test_presence_priority_alert_speaking_thinking(self):
        # Exercise the shipped v3.2 function instead of matching old ternaries.
        start = HTML.index("const PRESENCE_STATES =")
        end = HTML.index("window.__derivePresenceState =", start)
        poses = HTML[HTML.index("const HUD_POSES = "):HTML.index("const poseAsset = ")]
        script = poses + HTML[start:end] + """
          const window = {}, VoiceWave = {speaking:true};
          const ccState = {pending:1, running:1}, lastHudUpdate = performance.now();
          console.log(derivePresenceState());
          ccState.pending = 0;
          console.log(derivePresenceState());
          VoiceWave.speaking = false;
          console.log(derivePresenceState());
          ccState.running = 0;
          console.log(derivePresenceState());
        """
        states = subprocess.check_output(["node", "-"], input=script, text=True)
        self.assertEqual(states.splitlines(), ["alert", "speaking", "thinking", "idle"])

    def test_music_never_forces_speaking(self):
        # music ducks under voice; no path sets VoiceWave.speaking
        self.assertEqual(HTML.count("VoiceWave.speaking="), 0)
        self.assertIn("ducked under voice", HTML)

    def test_reduced_motion_respected(self):
        self.assertIn("prefers-reduced-motion:reduce", HTML)


if __name__ == "__main__":
    unittest.main()
