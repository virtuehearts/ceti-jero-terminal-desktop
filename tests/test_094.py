"""0.9.4: PR #17 UI audit + voice presence fix.

The briefing/notification audio element must drive the speaking
waveform, each element owns its analyser, and a stale pause from a
non-active clip must not clear the speaking state (A -> B -> A).
"""
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class VoicePresenceWiring(unittest.TestCase):
    def test_notification_audio_is_hooked(self):
        html = (ROOT / "index.html").read_text("utf8")
        self.assertIn(
            "audio=notificationAudio=new Audio(r.clip.src);\n"
            "            VoiceWave.hook(notificationAudio);",
            html,
        )
        self.assertIn("el._waveAnalyser", html)
        self.assertIn("this.active=el;this.analyser=el._waveAnalyser", html)
        self.assertIn("if(this.active!==el)return;", html)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_aba_replay_and_briefing_drive_speaking(self):
        html = (ROOT / "index.html").read_text("utf8")
        match = re.search(
            r"const VoiceWave=\{.*?\n        \}\};", html, re.S)
        self.assertIsNotNone(match, "VoiceWave definition not found")
        harness = """
let analyserSeq = 0;
class FakeAnalyser {
  constructor() { this.id = ++analyserSeq; this.fftSize = 0; }
  connect() {}
}
class FakeAudioContext {
  constructor() { this.state = "running"; this.destination = {}; }
  resume() {}
  createMediaElementSource(el) { return { el, connect() {} }; }
  createAnalyser() { return new FakeAnalyser(); }
}
global.window = { AudioContext: FakeAudioContext };
function fakeEl(name) {
  const listeners = {};
  return {
    name, dataset: {},
    addEventListener(ev, fn) { (listeners[ev] ||= []).push(fn); },
    fire(ev) { (listeners[ev] || []).forEach(fn => fn()); },
  };
}
function check(cond, msg) { if (!cond) throw new Error(msg); }
""" + match.group(0) + """
const A = fakeEl("A"), B = fakeEl("B"), briefing = fakeEl("briefing");
[A, B, briefing].forEach(el => VoiceWave.hook(el));

// Briefing/notification playback drives speaking state.
briefing.fire("play"); briefing.fire("playing");
check(VoiceWave.speaking, "briefing did not set speaking");
check(VoiceWave.active === briefing, "briefing not active");
check(VoiceWave.analyser === briefing._waveAnalyser,
      "briefing analyser not selected");
briefing.fire("ended");
check(!VoiceWave.speaking, "briefing end did not clear speaking");

// A plays, then B takes over; A's late pause must not clear B.
A.fire("play"); A.fire("playing");
check(VoiceWave.active === A && VoiceWave.analyser === A._waveAnalyser,
      "A not active with its own analyser");
B.fire("play"); B.fire("playing");
check(VoiceWave.active === B && VoiceWave.analyser === B._waveAnalyser,
      "B not active with its own analyser");
check(A._waveAnalyser !== B._waveAnalyser, "analysers must be per-element");
A.fire("pause");
check(VoiceWave.speaking && VoiceWave.active === B,
      "stale A pause cleared B speaking state");

// Replay A after B: analyser must point back at A.
A.fire("play"); A.fire("playing");
check(VoiceWave.active === A && VoiceWave.analyser === A._waveAnalyser,
      "replayed A did not reclaim active/analyser");
B.fire("pause");
check(VoiceWave.speaking && VoiceWave.active === A,
      "stale B pause cleared replayed A");
A.fire("ended");
check(!VoiceWave.speaking && VoiceWave.active === null,
      "active clip end did not clear speaking");
console.log("voice-presence-ok");
"""
        with tempfile.TemporaryDirectory() as tmp:
            script = pathlib.Path(tmp) / "voice_presence.js"
            script.write_text(harness, "utf8")
            result = subprocess.run(
                ["node", str(script)], capture_output=True, text=True,
                timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("voice-presence-ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
