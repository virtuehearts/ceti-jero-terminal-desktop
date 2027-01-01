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

    def test_crash(self):
        with tempfile.TemporaryDirectory() as d:
            matrix = p.crashes(Path(d))
            self.assertEqual([v["attempts"] for v in matrix.values()], [0,1,1,1])
            self.assertTrue(all(v["held"] for v in matrix.values()))

    def test_pressure(self):
        with tempfile.TemporaryDirectory() as d:
            report = p.pressure(Path(d))
            self.assertEqual(len(report), 6)
            for row in report.values():
                self.assertIn("parked", row["events"])
                self.assertEqual(row["events"][-1], "recovered")
                self.assertLessEqual(row["polls"], 5)
                self.assertGreaterEqual(row["cpu_ms"], 0)

    def test_hud(self):
        self.assertEqual(p.recovery_status({"skipped":"task held","status":{"task_state":"uncertain"}}),
                         {"task_state":"uncertain"})
        with self.assertRaises(p.Refused):
            p.recovery_status({"status":{"task_state":"running"}})
