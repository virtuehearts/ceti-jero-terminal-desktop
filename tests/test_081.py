import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from node import voice_output

ROOT = Path(__file__).resolve().parent.parent


def write_wav(path, samples, rate=8000, channels=1):
    frames = b""
    for s in samples:
        v = int(max(-1.0, min(1.0, s)) * 32767)
        frames += struct.pack("<h", v) * channels
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


class PeaksFromRealSamples(unittest.TestCase):
    def test_peaks_buckets(self):
        samples = [0.0] * 100 + [0.9] * 100 + [-0.5] * 100 + [0.1] * 100
        got = voice_output.peaks(samples, buckets=4)
        self.assertEqual(got, [0.0, 0.9, 0.5, 0.1])
        self.assertEqual(voice_output.peaks([], 8), [0.0] * 8)
        self.assertTrue(voice_output.has_audible(got))
        self.assertFalse(voice_output.has_audible([0.0] * 8))

    def test_wav_clip_metadata_and_peaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice-local-1795148955089.wav"
            # quiet, loud, quiet: bars must follow the samples
            samples = ([0.05 * math.sin(i / 5) for i in range(800)] +
                       [0.95 * math.sin(i / 5) for i in range(800)] +
                       [0.05 * math.sin(i / 5) for i in range(800)])
            write_wav(path, samples)
            clip = voice_output.wav_clip(path, buckets=12)
            self.assertEqual(clip["filename"], path.name)
            self.assertAlmostEqual(clip["duration"], 0.3, places=2)
            self.assertEqual(clip["sample_rate"], 8000)
            self.assertEqual(len(clip["peaks"]), 12)
            self.assertGreater(max(clip["peaks"][4:8]), 0.9)
            self.assertLess(max(clip["peaks"][:4]), 0.1)
            self.assertLess(max(clip["peaks"][8:]), 0.1)

    def test_wav_clip_stereo_and_empty_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice-local-1795148955090.wav"
            write_wav(path, [0.5] * 400, channels=2)
            clip = voice_output.wav_clip(path, buckets=4)
            self.assertEqual(clip["channels"], 2)
            self.assertTrue(all(abs(v - 0.5) < 0.01
                                for v in clip["peaks"]))
            empty = Path(tmp) / "voice-local-1795148955091.wav"
            write_wav(empty, [])
            with self.assertRaises(ValueError):
                voice_output.wav_clip(empty)

    def test_real_mya03_sample_peaks(self):
        clip = voice_output.wav_clip(ROOT / "mya-03.wav")
        self.assertGreater(clip["duration"], 1)
        self.assertEqual(len(clip["peaks"]),
                         voice_output.DEFAULT_BUCKETS)
        self.assertTrue(voice_output.has_audible(clip["peaks"]))


class ClipNamesAndPlayerMath(unittest.TestCase):
    def test_filename_and_safe_path(self):
        self.assertEqual(voice_output.clip_filename(1795148955089),
                         "voice-local-1795148955089.wav")
        with tempfile.TemporaryDirectory() as tmp:
            ok = voice_output.safe_clip_path(
                tmp, "voice-local-1795148955089.wav")
            self.assertEqual(ok.parent, Path(tmp).resolve())
            for bad in ("../voice-local-1795148955089.wav",
                        "voice-local-1.wav", "notes.md",
                        "/etc/passwd", "voice-local-1795148955089.mp3"):
                with self.assertRaises(ValueError, msg=bad):
                    voice_output.safe_clip_path(tmp, bad)

    def test_progress_seek_duration_share(self):
        self.assertEqual(voice_output.progress_fraction(1, 4), 0.25)
        self.assertEqual(voice_output.progress_fraction(9, 4), 1.0)
        self.assertEqual(voice_output.progress_fraction(1, 0), 0.0)
        self.assertEqual(voice_output.seek_time(0.5, 4), 2.0)
        self.assertEqual(voice_output.seek_time(2, 4), 4.0)
        self.assertEqual(voice_output.format_duration(3.25), "3.2s")
        self.assertEqual(voice_output.format_duration(65), "1:05.0")
        payload = voice_output.share_payload(
            {"filename": "voice-local-1795148955089.wav"}, "hello")
        self.assertEqual(payload["filename"],
                         "voice-local-1795148955089.wav")
        with self.assertRaises(ValueError):
            voice_output.share_payload({}, "x")


class AppWiring(unittest.TestCase):
    def test_backend_clip_actions(self):
        app = (ROOT / "app.py").read_text()
        for token in ("voice_output.wav_clip", "voiceClip",
                      "safe_clip_path", "clip_filename",
                      "memories_used", "model_label"):
            self.assertIn(token, app, token)

    def test_frontend_output_waveform_and_actions(self):
        html = (ROOT / "index.html").read_text()
        for token in ("OutputWave", "peaksFromBuffer",
                      "decodeAudioData", "vo-bars", "#17cfff",
                      "GENERATE VOICE", "OUTPUTTED AUDIO",
                      "Save voice", "SHARE", "COPY", "DELETE",
                      "REGENERATE", "Click to seek",
                      "navigator.share", "canShare",
                      "delete m.voice.src", "autoVoice",
                      "voiceNext", "msg-actions"):
            self.assertIn(token, html, token)
        # green presence waveform coexists, labelled separately
        self.assertIn("VoiceWave", html)
        self.assertIn("#39ff9c", html)
        self.assertIn("IDLE · SILENT", html)


if __name__ == "__main__":
    unittest.main()
