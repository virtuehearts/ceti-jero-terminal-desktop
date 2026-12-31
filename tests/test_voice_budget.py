from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import app
import test_speech_service as fixture
from node.speech import Resident
from node.voice import VoiceQueue
from node.voice_budget import decide


class Budget(unittest.TestCase):
    def test_headroom(self):
        for render, model in [(True, False), (False, True)]:
            def allow(free, cold=True):
                return decide(free, cold=cold, rendering=render, model_loaded=model)["allowed"]
            self.assertFalse(allow(None))
            self.assertFalse(allow(3000))
            self.assertTrue(allow(3000, False))
            self.assertTrue(allow(5000))
            self.assertFalse(allow(200, False))

    def test_pressure_releases_child_and_next_request_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            readings = iter([5000, 100, 5000])
            service = Resident(lambda: [sys.executable, "-u", "-c", fixture.FIXTURE, fixture.RECORDING],
                               admission=lambda cold: decide(next(readings), cold=cold,
                                                             rendering=True, model_loaded=False))
            try:
                out = Path(d) / "allowed.wav"
                self.assertEqual(service.submit("fixture", out).result(8), out)
                first = service.proc
                held = Path(d) / "held.wav"
                with self.assertRaisesRegex(RuntimeError, "headroom"):
                    service.submit("fixture", held).result(8)
                self.assertFalse(held.exists())
                self.assertIsNotNone(first.poll())
                self.assertEqual(service.submit("fixture", out).result(8), out)
                self.assertIsNot(service.proc, first)
            finally:
                service.interrupt(close=True)

    def test_mute_and_explicit_stop(self):
        q = VoiceQueue()
        with patch.object(app, "VOICE", q), patch.object(app.SPEECH, "interrupt"):
            q.enqueue("routine", kind="reply")
            q.enqueue("decision", kind="approval", urgent=True)
            app.handle(dict(action="voiceControl", muted=True))
            self.assertEqual(q.status()["queued"], 1)
            app.handle(dict(action="voiceControl", interrupt=True))
            self.assertEqual(q.status()["queued"], 0)
