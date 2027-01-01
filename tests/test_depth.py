import tempfile
import unittest
from pathlib import Path
from tools import proof_soak as p


class Depth(unittest.TestCase):
    def test_day(self):
        with tempfile.TemporaryDirectory() as d:
            result = p.day(Path(d))
            self.assertEqual(result["kinds"], dict(research=125, code=125, render=125, chat=125))
            self.assertEqual((result["heartbeats"], result["ticks"]), (24, 1440))
            self.assertGreater(result["samples"], 20)
            self.assertIsInstance(result["bytes_per_minute"], float)
