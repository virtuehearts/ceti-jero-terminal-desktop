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
