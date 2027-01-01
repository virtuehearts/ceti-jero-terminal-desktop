import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import ci_discover as ci


class CIVisibility(unittest.TestCase):
    def run_fake(self, output, code=0):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ci.subprocess, "Popen") as launch, \
                patch("sys.stdout", new_callable=io.StringIO) as console:
            proc = launch.return_value
            proc.stdout = io.StringIO(output)
            proc.wait.return_value = code
            path = Path(tmp)/"results.txt"
            result = ci.run(["fake"], path)
            launch.assert_called_once()
            return result, console.getvalue(), path.read_text(encoding="utf8")

    def test_failure_is_named_and_not_retried(self):
        rc, output, report = self.run_fake("FAIL: test_x (case.X.test_x)\nprivate-body\nRan 1 test in 1s\nFAILED (failures=1)\n", 1)
        self.assertNotEqual(rc, 0)
        self.assertIn("::error::FAIL: test_x", output)
        self.assertIn("test_x", report)
        self.assertNotIn("private-body", report)

    def test_no_green_after_failure_or_empty_discovery(self):
        for prefix in ("FAIL: test_x (case.X.test_x)\n", "test_x (x.X) ... skipped ''\n", "retrying failed test\n"):
            self.assertNotEqual(self.run_fake(prefix+"Ran 1 test in 1s\nOK\n")[0], 0)
        self.assertNotEqual(self.run_fake("Ran 0 tests in 0s\nOK\n")[0], 0)
        self.assertNotEqual(self.run_fake("")[0], 0)

    def test_skip_reason_and_totals_visible(self):
        rc, output, report = self.run_fake("test_y (case.Y) ... skipped 'needs Windows'\nRan 2 tests in 0.3s\nOK (skipped=1)\n")
        self.assertEqual(rc, 0)
        self.assertIn("needs Windows", report)
        self.assertIn("1 passed", output)
