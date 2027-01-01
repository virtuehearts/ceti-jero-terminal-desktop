import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import laptop_proof as proof


class FollowUp(unittest.TestCase):
    def test_gpu_unknown_reason_in_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(proof, "_gpu_name", create=True, side_effect=PermissionError("private")), \
                    patch.object(proof, "preflight", return_value=["fixture"]):
                proof.suite(folder, "real", 1)
            env = json.loads((folder/"suite.json").read_text())["environment"]
            self.assertIsNone(env["gpu"])
            self.assertEqual(env["gpu_error"], "PermissionError")
            self.assertNotIn("private", str(env))
