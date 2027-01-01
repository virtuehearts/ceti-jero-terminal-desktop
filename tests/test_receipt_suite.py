import json
import tempfile
import unittest
from pathlib import Path
from tools import proof_common as pc, proof_native_dialog as native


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
                result = lp.execute([sys.executable, "-c", code], root, .4)
                self.assertEqual(result, expected)
            (root/"STOP").touch()
            self.assertEqual(lp.execute([sys.executable, "-c", "pass"], root, 4), "stopped")
            record = lp.suite(root, "fixture", 2)
            self.assertEqual(record["status"], "stopped")
            self.assertEqual(json.loads((root/"suite.json").read_bytes())["completed"], [])
            with self.assertRaises(FileExistsError):
                lp.suite(root, "fixture", 2)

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
