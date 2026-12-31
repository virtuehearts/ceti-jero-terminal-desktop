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
        n = Notifier(whatsapp=lambda text: calls.append(text) or "queued", quiet_hours=(22, 7), history_path=self.path)
        self.assertFalse(n.notify("heartbeat_material", "fixture", now=self.now)["sent"])
        self.assertFalse(n.notify("routine", "fixture", now=self.now)["sent"])
        self.assertEqual(calls, [])
        self.assertTrue(n.notify("approval_needed", "decision", now=self.now)["sent"])
        self.assertEqual(calls, ["decision"])

    def test_restart_caps_and_expiry(self):
        def attempt(key, delay):
            n = Notifier(voice=lambda *_: True, history_path=self.path, max_per_hour=2)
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
            return Notifier(voice=lambda *_: True, history_path=self.path).notify("job_done", "one", now=self.now)["sent"]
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

    def test_urgent_storage_failure(self):
        self.path.mkdir()
        calls = []
        n = Notifier(voice=lambda event, text: calls.append(text), history_path=self.path)
        result = n.notify("approval_needed", "decision")
        self.assertEqual(calls, ["decision"])
        self.assertIn("storage_warning", result)

    def test_delivery_retry(self):
        for path in (self.path, None):
            def fail(*_):
                raise OSError("offline")
            n = Notifier(voice=fail, history_path=path)
            self.assertFalse(n.notify("job_done", "done")["sent"])
            n.voice = lambda *_: True
            self.assertTrue(n.notify("job_done", "done")["sent"])

    def test_stop(self):
        calls = []
        n = Notifier(voice=lambda *_: calls.append(True), history_path=self.path)
        n.set_stopped(True)
        self.assertFalse(n.notify("approval_needed", "urgent")["sent"])
        self.assertTrue(Notifier(history_path=self.path).stopped())
        self.assertEqual(calls, [])
        n.set_stopped(False)
        self.assertTrue(n.notify("approval_needed", "urgent")["sent"])

    def test_stop_during_delay(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from node.wa_bridge import WhatsAppBridge
        bridge = SimpleNamespace(limiter=Mock(), _send=Mock())
        bridge.limiter.delay_before_next.return_value = 1
        n = Notifier(history_path=self.path)
        with patch("node.wa_bridge.time.sleep", side_effect=lambda _: n.set_stopped(True)):
            self.assertFalse(WhatsAppBridge.deliver(bridge, dict(text="fixture"), stopped=n.stopped))
        bridge._send.assert_not_called()

    def test_no_false_success_or_partial_replay(self):
        n = Notifier(voice=lambda *_: {"state": "muted"}, whatsapp=lambda *_: None,
                     history_path=self.path)
        self.assertFalse(n.notify("job_done", "done")["sent"])
        n.whatsapp = lambda *_: "queued"
        self.assertTrue(n.notify("job_done", "done")["sent"])
        self.assertFalse(n.notify("job_done", "done")["sent"])
