import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from tools import proof_common as pc, proof_native_dialog as native


def pid_alive(pid):
    """True if pid is a live process. Windows-safe: os.kill(pid, 0) would
    terminate the process there, so query the handle instead. A POSIX
    zombie counts as dead: it holds no RAM, it is only unreaped."""
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def force_kill(pid):
    """Best-effort cleanup so a failed assertion never leaks a sleeper."""
    if not pid_alive(pid):
        return
    if os.name == "nt":
        import subprocess
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, timeout=10)
    else:
        import signal
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


class Integrity(unittest.TestCase):
    def test_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            native.main(["--out", d])
            receipt = root / "native.json"
            row = json.loads(receipt.read_bytes())
            self.assertEqual(row["schema"], 2)
            for update in ({"schema": 7}, {"mode":"real"}, {"metrics":{"captures": None}}):
                forged = dict(row, **update)
                forged.pop("sha256")
                forged["sha256"] = pc.checksum(forged)
                with self.assertRaises(ValueError):
                    pc.validate(forged)
            pc.read(root, "native", "fixture")
            a,b = root.glob("*.png")
            a.write_bytes(b.read_bytes())
            with self.assertRaises(ValueError):
                pc.read(root, "native", "fixture")
            for data in (b"{", json.dumps(dict(row, os="changed")).encode()):
                receipt.write_bytes(data)
                with self.assertRaises(ValueError):
                    pc.read(root, "native", "fixture")
            with self.assertRaises(FileExistsError):
                native.main(["--out", d])

    def test_partial(self):
        from tools import laptop_proof as lp
        import sys
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for code, expected in [("raise SystemExit(2)", "crash"), ("import time;time.sleep(9)", "timeout")]:
                result = lp.execute([sys.executable, "-c", code], root,
                                    15 if expected == "crash" else .4)
                self.assertEqual(result, expected)
            (root/"STOP").touch()
            self.assertEqual(lp.execute([sys.executable, "-c", "pass"], root, 4), "stopped")
            record = lp.suite(root, "fixture", 2)
            self.assertEqual(record["status"], "stopped")
            self.assertEqual(json.loads((root/"suite.json").read_bytes())["completed"], [])
            with self.assertRaises(FileExistsError):
                lp.suite(root, "fixture", 2)

    def test_tree_kill(self):
        # Regression: STOP/timeout used to kill only the direct child,
        # orphaning resident workers the probe spawned. The grandchild
        # ignores SIGTERM, so POSIX must escalate to SIGKILL on the
        # process group; Windows must taskkill the tree. Either way the
        # grandchild must be dead when execute returns (bounded poll).
        from tools import laptop_proof as lp
        grandchild = ("import signal, time;"
                      "signal.signal(signal.SIGTERM, signal.SIG_IGN);"
                      "time.sleep(60)")
        child = ("import subprocess, sys, time;"
                 f"worker = subprocess.Popen([sys.executable, '-c', {grandchild!r}]);"
                 "open(sys.argv[1], 'w').write(str(worker.pid));"
                 "time.sleep(60)")
        for mode in ("timeout", "stopped"):
            with tempfile.TemporaryDirectory() as d:
                root = Path(d)
                pid_file = root / "grandchild.pid"
                if mode == "stopped":
                    def stop_when_spawned():
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline and not pid_file.exists():
                            time.sleep(.05)
                        (root / "STOP").touch()
                    threading.Thread(target=stop_when_spawned, daemon=True).start()
                    result = lp.execute([sys.executable, "-c", child, str(pid_file)],
                                        root, 30, grace=1)
                else:
                    result = lp.execute([sys.executable, "-c", child, str(pid_file)],
                                        root, 2, grace=1)
                self.assertEqual(result, mode)
                pid = int(pid_file.read_text())
                try:
                    deadline = time.monotonic() + 5
                    while pid_alive(pid) and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertFalse(pid_alive(pid),
                                     f"grandchild {pid} survived {mode}")
                finally:
                    force_kill(pid)
        # Normal completion path is unchanged.
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(
                lp.execute([sys.executable, "-c", "pass"], Path(d), 10), "pass")

    def test_stamp(self):
        from tools import laptop_proof as lp
        stamp = lp.environment(Path.cwd())
        self.assertGreater(stamp["disk_free"], 0)
        self.assertGreater(stamp["ram_free"], 0)
        self.assertTrue(stamp["python"])
        self.assertNotIn(str(Path.home()), json.dumps(stamp))
        self.assertIsNone(stamp["loopback"])

    def test_preflight(self):
        from tools import laptop_proof as lp
        from unittest.mock import patch
        with patch.object(lp, "dependencies", return_value=["missing Pillow"]):
            self.assertEqual(lp.preflight({}), ["missing Pillow"])
        with patch.object(lp, "preflight", return_value=["missing voice"]), tempfile.TemporaryDirectory() as d:
            record = lp.suite(Path(d), "real", 7200)
            self.assertEqual(record["completed"], [])
            self.assertEqual(record["status"], "preflight-failed")
