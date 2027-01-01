"""Exercise first-run refusals without real state or network."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from node import loras
from tools import laptop_proof, package_release, proof_live_quality


class CleanStart(unittest.TestCase):
    def test_package_gate_and_fetch_missing_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cli = Path(__file__).resolve().parents[1]/"tools"/"fetch_lora.py"
            result = subprocess.run([sys.executable, str(cli), "--root", d, "--from-file", "missing.gguf"],
                                    cwd=root, capture_output=True, timeout=20)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertIn(b"manifest", result.stderr)
            with patch.object(package_release, "ROOT", root), \
                    patch.object(package_release, "package", side_effect=PermissionError()), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(package_release.main(["unused.zip"]), 1)
                self.assertIn("blocked", err.getvalue())

    def test_malformed_and_fresh_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = loras.manifest_path(root)
            path.parent.mkdir()
            for bad in ([], {"schema": loras.MANIFEST_SCHEMA, "loras": [None]}):
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    loras.package_check(root)
            path.write_bytes(loras.manifest_path(Path(__file__).resolve().parents[1]).read_bytes())
            with self.assertRaisesRegex(ValueError, "release blocked"):
                loras.package_check(root)

    def test_no_config_no_identity_no_http_no_voice_launch(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, CETI_NODE_ROOT=tmp, LOCALAPPDATA=tmp), \
                patch("http.client.HTTPConnection") as request, patch("subprocess.run") as voice:
            with self.assertRaises(proof_live_quality.Refused):
                proof_live_quality.routes(True, {})
            issues = laptop_proof.preflight({})
            self.assertTrue(any("Home" in s for s in issues))
            request.assert_not_called()
            voice.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("identity.dat")))

    def test_invalid_output_parent_returns_plain_error(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "argv", ["proof", "--out", __file__]), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(laptop_proof.main(), 1)
            self.assertIn("proof folder", err.getvalue())
