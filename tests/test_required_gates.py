import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import laptop_proof as runner, proof_common as pc, receipt_triage as triage
from test_receipt_triage import receipt_set, write


class RequiredGates(unittest.TestCase):
    def test_stop_before_hardware_and_voice_preflight(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, "environment", return_value={}) as hw, \
                patch.object(runner, "preflight", return_value=[]) as pre:
            root = Path(tmp)
            (root/"STOP").touch()
            self.assertEqual(runner.suite(root, "real", 60)["status"], "stopped")
            pre.assert_not_called()
            hw.assert_not_called()

    def test_real_speech_requires_analyser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt_set(root)
            path = root/"tts.json"
            data = json.loads(path.read_bytes())
            data.update(mode="real")
            data["metrics"].update(engine="PocketTTS", idle_ram_bytes=100)
            for audio in (None, {}, dict(peak=.1, aperture=1, silent_frames=1, bad_frames=1)):
                if audio is not None:
                    data["metrics"]["web_audio"] = audio
                with self.assertRaises(ValueError):
                    pc.validate(write(path, data))

    def test_missing_gate_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt_set(root)
            for name, key in (("quality","port"), ("parking","port"), ("soak","seconds"),
                              ("tts","cold"), ("native","captures")):
                path = root/(name+".json")
                row = json.loads(path.read_bytes())
                del row["metrics"][key]
                write(path, row)
                status, note, _ = triage.inspect(root, name, "fixture")
                self.assertEqual(status, "unknown", name)
                self.assertIn("metrics."+key, note)
