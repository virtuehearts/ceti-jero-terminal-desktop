import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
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

    def test_pressure_quantized_sleep_does_not_self_refuse(self):
        # Windows timer quantization (~15.6ms) wakes a 25ms sleep early;
        # the old single-sleep fixture then tripped its own 20ms floor
        # (backpressure-loop) though the queue was never at fault.
        # Simulate: every sleep advances the clock at most 15.6ms.
        now = [1000.0]
        sleeps = []
        def quantized_sleep(seconds):
            sleeps.append(seconds)
            now[0] += min(seconds, .0156)
        with tempfile.TemporaryDirectory() as d, \
                patch.object(p.time, "monotonic", lambda: now[0]), \
                patch.object(p.time, "sleep", quantized_sleep):
            report = p.pressure(Path(d))
        self.assertEqual(len(report), 6)
        for row in report.values():
            self.assertIn("parked", row["events"])
            self.assertEqual(row["events"][-1], "recovered")
            self.assertGreaterEqual(row["min_interval_ms"], 20)
        intervals = sum(row["polls"] - 1 for row in report.values())
        # Early wakes were re-slept to the deadline, not accepted.
        self.assertGreater(len(sleeps), intervals)
        self.assertTrue(any(s > .0156 for s in sleeps))

    def test_hud(self):
        self.assertEqual(p.recovery_status({"skipped":"task held","status":{"task_state":"uncertain"}}),
                         {"task_state":"uncertain"})
        with self.assertRaises(p.Refused):
            p.recovery_status({"status":{"task_state":"running"}})
