from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from node.loop import Notifier
from node.notice_window import quiet, quiet_hours
from node.wake_budget import WakeBudget


class NoticeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "notices.sqlite"
        self.now = datetime(2026, 12, 9, 23).timestamp()

    def test_hours(self):
        self.assertTrue(quiet(self.now, quiet_hours("22-7")))
        self.assertFalse(quiet(self.now, quiet_hours("5-7")))
        self.assertFalse(quiet(self.now, quiet_hours("")))
        with self.assertRaises(ValueError):
            quiet_hours("25-7")

    def test_quiet_and_urgent(self):
        calls = []
        n = Notifier(whatsapp=calls.append, quiet_hours=(22, 7), history_path=self.path)
        self.assertFalse(n.notify("heartbeat_material", "fixture", now=self.now)["sent"])
        self.assertFalse(n.notify("routine", "fixture", now=self.now)["sent"])
        self.assertEqual(calls, [])
        self.assertTrue(n.notify("approval_needed", "decision", now=self.now)["sent"])
        self.assertEqual(calls, ["decision"])

    def test_restart_caps_and_expiry(self):
        def attempt(key, delay):
            n = Notifier(history_path=self.path, max_per_hour=2)
            return n.notify("job_done", "synthetic_notice", key, self.now + delay)
        self.assertTrue(attempt("a", 0)["sent"])
        self.assertFalse(attempt("b", 1)["sent"])
        self.assertTrue(attempt("b", 60)["sent"])
        self.assertFalse(attempt("c", 120)["sent"])
        self.assertFalse(attempt("a", 7200)["sent"])
        self.assertTrue(attempt("a", 86400)["sent"])
        self.assertNotIn(b"synthetic_notice", self.path.read_bytes())

    def test_racing_notifiers(self):
        def send(_):
            return Notifier(history_path=self.path).notify("job_done", "one", now=self.now)["sent"]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(send, range(4))), 1)

    def test_unavailable_storage(self):
        self.path.mkdir()
        self.assertFalse(Notifier(history_path=self.path).notify("job_done", "one")["sent"])

    def test_wake_limits(self):
        clock = [0]
        b = WakeBudget(clock=lambda: clock[0])
        self.assertEqual((b.max_tool_calls, b.max_seconds, b.max_retries), (8, 120, 2))
        self.assertTrue(all(b.charge_tool("test") for _ in range(8)))
        self.assertFalse(b.charge_tool("test"))
        b = WakeBudget(clock=lambda: clock[0])
        clock[0] = 120
        self.assertFalse(b.charge_tool("test"))
