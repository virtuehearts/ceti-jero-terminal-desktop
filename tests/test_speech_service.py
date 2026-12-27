"""Real subprocess IPC using a recorded WAV fixture, no model inference."""
import sys
import tempfile
import unittest
from pathlib import Path

from node.speech import Resident
from node.voice import VoiceQueue
from node.voice_output import wav_clip

ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "mya-03.wav"
FIXTURE = """
import json, shutil, sys, time
for raw in sys.stdin:
    path, text = json.loads(raw)
    if text == "wait":
        time.sleep(60)
    shutil.copyfile(sys.argv[1], path)
    print(json.dumps(path), flush=True)
"""


class SpeechTests(unittest.TestCase):
    def test_two_clips_share_one_child_and_playback_is_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            s = Resident(lambda: [sys.executable, "-u", "-c", FIXTURE, RECORDING])
            try:
                for i in range(2):
                    out = Path(d) / f"{i}.wav"
                    s.submit("fixture", out).result(5)
                    if not i:
                        first = s.proc
                    self.assertIs(first, s.proc)
                    self.assertGreater(wav_clip(out)["duration"], 0)
                self.assertIsNone(s.playing)
                s.ack("first","playing")
                s.ack("second","playing")
                s.ack("first","ended")
                self.assertEqual(s.playing, "second")
                s.ack("second","pause")
                self.assertIsNone(s.playing)
            finally:
                s.interrupt(close=True)

    def test_interrupt_and_recover(self):
        with tempfile.TemporaryDirectory() as d:
            s = Resident(lambda: [sys.executable, "-u", "-c", FIXTURE, RECORDING])
            try:
                out = Path(d) / "fixture.wav"
                a = s.submit("wait", out)
                b = s.submit("wait", out)
                s.interrupt()
                from concurrent.futures import CancelledError
                for f in (a,b):
                    with self.assertRaises(CancelledError):
                        f.result(5)
                self.assertEqual(s.submit("fixture", out).result(5),out)
            finally:
                s.interrupt(close=True)

    def test_env_change_respawns_resident_child(self):
        with tempfile.TemporaryDirectory() as d:
            s = Resident(lambda: [sys.executable, "-u", "-c", FIXTURE, RECORDING])
            try:
                out = Path(d) / "fixture.wav"
                s.submit("fixture", out, {"HF_TOKEN": "one"}).result(5)
                first = s.proc
                s.submit("fixture", out, {"HF_TOKEN": "one"}).result(5)
                self.assertIs(first, s.proc)
                s.submit("fixture", out, {"HF_TOKEN": "two"}).result(5)
                self.assertIsNot(first, s.proc)
                second = s.proc
                s.submit("fixture", out).result(5)
                self.assertIsNot(second, s.proc)
            finally:
                s.interrupt(close=True)

    def test_reply_correlation(self):
        q = VoiceQueue()
        q.enqueue("briefing", "system")
        first = q.enqueue("one")
        second = q.enqueue("two")
        self.assertEqual(q.take(second["seq"])["text"], "two")
        self.assertIsNone(q.take(second["seq"]))
        self.assertEqual(q.take()["text"], "briefing")
        self.assertIsNone(q.take())
        self.assertEqual(q.take(first["seq"])["text"], "one")
