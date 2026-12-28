"""Windows uses the real setup script with private stub commands in a temp tree."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import app
import core
import runtime_check

ROOT = Path(__file__).resolve().parents[1]


class PortableFailures(unittest.TestCase):
    def test_broken_environment_even_with_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "runtime/env/ready092"
            marker.parent.mkdir(parents=True)
            marker.touch()
            (root / "requirements.txt").write_text("segno==1.6.6")
            with patch.object(runtime_check, "ROOT", root), \
                    patch.object(runtime_check.sys, "version_info", (3, 12)), \
                    patch.object(runtime_check.metadata, "version", return_value="1.6.6"), \
                    patch.object(runtime_check, "import_module", side_effect=ImportError("broken")):
                with self.assertRaises(ImportError):
                    runtime_check.check("worker")

    def test_render_clock_gap_does_not_replay_missed_intervals(self):
        # A forward wall-clock jump inside a fixture render. Real signed queue and SQLite.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clock = [time.time() - 18000]
            def render(options):
                clock[0] += 18000
                return {"name": "fixture"}
            with patch.multiple(app, NODE_ROOT=root, RUN=root, WORK=root, station=None,
                                cancel=app.threading.Event(), render=render), \
                    patch.object(app, "governor_probe", create=True, return_value={}), \
                    patch.object(app, "on_job_outcome"), patch.object(app, "progress"), \
                    patch.object(time, "time", side_effect=lambda: clock[0]):
                station = app.station = core.Station(app, root / "profile")
                try:
                    station.control(dict(cmd="add", kind="image", items=["fixture"], repeat=3600))
                    station.once()
                    station.once()
                    rows = station.listing()["jobs"]
                    self.assertEqual(sorted(r["state"] for r in rows), ["done", "queued"])
                    self.assertGreater(next(r["due"] for r in rows if r["state"] == "queued"), clock[0])
                finally:
                    station.quit.set()
                    station.vectors.close()


@unittest.skipUnless(os.name == "nt", "requires Windows PowerShell and cmd")
class SetupFailures(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        self.env = self.runtime / "env"
        self.marker = self.env / "ready092"
        script = (ROOT / "setup.ps1").read_text()
        # Substitute only executable names, leaving repair and branching code intact.
        script = script.replace("uv.exe", "uv.cmd").replace("python.exe", "python.cmd")
        (self.root / "setup.ps1").write_text(script, encoding="utf-8-sig")
        (self.root / "assets.json").write_text(json.dumps({"uv":["https://offline.invalid", ""]}))
        (self.root / "fixture.ps1").write_text("""
$ErrorActionPreference='Stop'
function Invoke-WebRequest { throw 'fixture offline' }
function Get-ItemProperty {
 if (Test-Path ./webview) { return @{pv='120.0.0.0'} }
}
& ./setup.ps1 -Component $args[0]
exit $LASTEXITCODE
""")
        self.uv = self.runtime / "uv.cmd"
        self.uv.write_text(r"""@echo off
if "%1"=="--version" exit /b 0
if "%1"=="venv" (
 mkdir "%~5\Scripts"
 echo @exit /b 0 > "%~5\Scripts\python.cmd"
 if exist badverify echo @exit /b 1 > "%~5\Scripts\python.cmd"
)
if "%1"=="pip" if exist interrupted exit /b 1
exit /b 0
""")

    def launch(self, mode="worker"):
        return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                               "-ExecutionPolicy", "Bypass", "-File", "fixture.ps1", mode],
                              cwd=self.root, capture_output=True, timeout=40)

    def broken(self):
        (self.env / "Scripts").mkdir(parents=True)
        (self.env / "Scripts/python.cmd").write_text("@exit /b 1\n")
        self.marker.touch()
        (self.env / "original").touch()

    def test_stale_marker_rebuilt(self):
        self.broken()
        self.assertEqual(self.launch().returncode, 0)
        self.assertTrue(self.marker.exists())
        self.assertFalse((self.env / "original").exists())

    def test_webview_missing_then_repaired(self):
        self.assertNotEqual(self.launch("desktop").returncode, 0)
        self.assertFalse(self.env.exists())
        (self.root / "webview").touch()
        self.assertEqual(self.launch("desktop").returncode, 0)

    def test_offline_first_install(self):
        self.uv.unlink()
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"download failed", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_package_failure_restores_previous_tree(self):
        self.broken()
        (self.root / "interrupted").touch()
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertTrue((self.env / "original").exists())
        self.assertFalse(self.marker.exists())

    def test_interrupted_folder_move_recovers_offline(self):
        self.assertEqual(self.launch().returncode, 0)
        self.env.rename(self.runtime / "env.rollback")
        self.uv.unlink()
        self.assertEqual(self.launch().returncode, 0)
        self.assertTrue(self.marker.exists())

    def test_partial_environment_with_saved_backup(self):
        self.assertEqual(self.launch().returncode, 0)
        self.env.rename(self.runtime / "env.rollback")
        self.broken()
        self.assertEqual(self.launch().returncode, 0)
        self.assertFalse((self.runtime / "env.rollback").exists())
        self.assertTrue(self.marker.exists())

    def test_locked_marker_then_retry(self):
        self.broken()
        with self.marker.open("rb"):
            self.assertNotEqual(self.launch().returncode, 0)
            self.assertTrue((self.env / "original").exists())
        self.assertEqual(self.launch().returncode, 0)

    def test_failed_verification_rolls_back_then_retries(self):
        self.broken()
        fault = self.root / "badverify"
        fault.touch()
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Verification failed", result.stderr)
        self.assertTrue((self.env / "original").exists())
        self.assertFalse(self.marker.exists())
        fault.unlink()
        self.assertEqual(self.launch().returncode, 0)
        self.assertTrue(self.marker.exists())
        self.assertFalse((self.env / "original").exists())

    def test_concurrent_install_lock_preserves_existing_tree(self):
        self.broken()
        with (self.runtime / "python-setup.lock").open("wb"):
            result = self.launch()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"already running", result.stderr)
            self.assertTrue(self.marker.exists())
            self.assertTrue((self.env / "original").exists())
        self.assertEqual(self.launch().returncode, 0)

    def test_optional_repair_keeps_worker_available(self):
        self.assertEqual(self.launch().returncode, 0)
        sentinel = self.env / "worker-sentinel"
        sentinel.touch()
        for component, folder in (("voice", "voice"), ("kaggle", "research")):
            with self.subTest(component=component):
                fault = self.root / "interrupted"
                fault.touch()
                self.assertNotEqual(self.launch(component).returncode, 0)
                self.assertFalse((self.runtime / folder).exists())
                self.assertTrue(self.marker.exists())
                self.assertTrue(sentinel.exists())
                fault.unlink()
                self.assertEqual(self.launch(component).returncode, 0)
                self.assertTrue((self.runtime / folder / "Scripts/python.cmd").is_file())
                self.assertTrue(sentinel.exists())
