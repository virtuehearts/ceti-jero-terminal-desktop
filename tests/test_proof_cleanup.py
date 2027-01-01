"""Real disposable process tree, including the root-exits-first interleaving."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psutil
from node import loras
from tools import laptop_proof as proof


class Cleanup(unittest.TestCase):
    def test_root_exits_first(self):
        code = """import subprocess, sys
from pathlib import Path
worker = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
Path(sys.argv[1]).write_text(str(worker.pid))
raise SystemExit(7)
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "worker.pid"
            status = proof.execute([sys.executable, "-c", code, str(path)], root, 30, grace=.25)
            pid = int(path.read_text())
            try:
                worker = psutil.Process(pid)
            except psutil.NoSuchProcess:
                worker = None
            try:
                self.assertEqual(status, "crash")
                if worker is not None:
                    try:
                        worker.wait(timeout=3)
                    except psutil.TimeoutExpired:
                        self.assertEqual(worker.status(), psutil.STATUS_ZOMBIE)
            finally:
                if worker and worker.is_running() and worker.status() != psutil.STATUS_ZOMBIE:
                    worker.kill()

    def test_artifact_read_errors_are_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = loras.load_manifest(Path(__file__).resolve().parents[1])
            name = manifest["loras"][0]["name"]
            with patch.object(loras, "load_manifest", return_value=manifest), \
                    patch.object(Path, "exists", return_value=True):
                for error in (PermissionError, IsADirectoryError, FileNotFoundError):
                    with self.subTest(error=error), patch.object(loras, "sha256_file", side_effect=error):
                        status = loras.lora_status(Path(tmp), name)
                        self.assertEqual(status["status"], "unreadable")
                        self.assertIn(error.__name__, status["label"])
