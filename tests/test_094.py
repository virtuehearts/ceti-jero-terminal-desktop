"""0.9.4/0.9.5: voice presence sessions (PR #17 audit + PR #18).

Briefing/notification audio drives the speaking waveform through
watchPlayback with its filename (clip-ID session acks); hooking it
again without a filename would break briefing acknowledgements.
Each element owns its analyser, replay A after B reclaims it, and a
stale pause/end from a non-active session must not clear speaking.
"""
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class VoicePresenceWiring(unittest.TestCase):
    def test_notification_audio_hooked_once_with_filename(self):
        html = (ROOT / "index.html").read_text("utf8")
        self.assertIn(
            "audio=notificationAudio=new Audio(r.clip.src);\n"
            "            watchPlayback(audio,r.clip.filename);",
            html,
        )
        self.assertNotIn("VoiceWave.hook(notificationAudio)", html)
        self.assertIn('clipId:"play-"+(++this.serial)', html)
        self.assertIn("finish(session,event)", html)
        self.assertIn("if(!session || this.active!==session)return;", html)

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
let api = null;
function notice() {}
function fakeEl(name) {
  const listeners = {};
  return {
    name, dataset: {}, paused: true, ended: false,
    addEventListener(ev, fn) { (listeners[ev] ||= []).push(fn); },
    fire(ev) { (listeners[ev] || []).forEach(fn => fn()); },
    pause() { this.paused = true; },
    play() { this.paused = false; this.ended = false;
             this.fire("play"); this.fire("playing"); },
    end() { this.ended = true; this.paused = true; this.fire("ended"); },
  };
}
function check(cond, msg) { if (!cond) throw new Error(msg); }
""" + match.group(0) + """
const A = fakeEl("A"), B = fakeEl("B"), briefing = fakeEl("briefing");
VoiceWave.hook(A, "voice-local-a.wav");
VoiceWave.hook(B, "voice-local-b.wav");
VoiceWave.hook(briefing, "voice-local-briefing.wav");

// Briefing/notification playback drives speaking state via its session.
briefing.play();
check(VoiceWave.speaking, "briefing did not set speaking");
check(VoiceWave.active && VoiceWave.active.audio === briefing,
      "briefing session not active");
check(VoiceWave.active.clipId, "briefing session has no clipId");
check(VoiceWave.analyser, "briefing analyser not selected");
briefing.end();
check(!VoiceWave.speaking && !VoiceWave.active,
      "briefing end did not clear speaking");

// A plays, then B takes over; A's late pause must not clear B.
A.play();
const analyserA = VoiceWave.analyser, clipA = VoiceWave.active.clipId;
check(VoiceWave.active.audio === A && analyserA, "A not active");
B.play();
const analyserB = VoiceWave.analyser;
check(VoiceWave.active.audio === B && analyserB, "B not active");
check(analyserA !== analyserB, "analysers must be per-element");
check(A.paused, "superseded A was not paused");
A.fire("pause");
check(VoiceWave.speaking && VoiceWave.active.audio === B,
      "stale A pause cleared B speaking state");

// Replay A after B: new clipId, analyser points back at A.
A.play();
check(VoiceWave.active.audio === A && VoiceWave.analyser === analyserA,
      "replayed A did not reclaim active/analyser");
check(VoiceWave.active.clipId !== clipA, "replay must mint a new clipId");
B.fire("pause");
check(VoiceWave.speaking && VoiceWave.active.audio === A,
      "stale B pause cleared replayed A");
A.end();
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
