"""Real state and signing, fixture providers, no external requests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import app
from node.autonomy import Writing, CLOUD, ROUTES
from node.autonomy_stop import DesktopChannel
from node.identity import Identity


class WritingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = Identity.load_or_create(self.root / "fixture.dat")
        self.r = self.restart()
        self.r.configure(4, channel=DesktopChannel())

    def restart(self):
        return Writing(self.root, Identity.load(self.root / "fixture.dat"))

    def task(self):
        return self.restart().status()["task"]

    def test_cloud_restart_requires_exact_review(self):
        tid = self.r.queue(CLOUD, "private brief")
        fn = Mock(return_value="private draft")
        self.restart().run(tid, fn)
        fn.assert_not_called()
        with self.assertRaises(ValueError):
            self.r.review(tid, {}, "approve")
        self.restart().review(tid, self.task(), "approve")
        self.restart().run(tid, fn)
        self.assertEqual(fn.call_count, 3)
        self.assertEqual(self.task()["state"], "done")
        audit = (self.root / "node-state/sysop-audit.log").read_text()
        self.assertNotIn("private", audit)
        self.assertIn("writing.approve", audit)

    def test_kill_and_resume(self):
        tid = self.r.queue(ROUTES[0], "test")

        def first(*_):
            self.restart().configure()
            return "outline"

        self.r.run(tid, first)
        self.assertFalse(self.restart().status()["enabled"])
        fn = Mock(return_value="draft")
        self.restart().run(tid, fn)
        fn.assert_not_called()
        self.r.configure(4, channel=DesktopChannel())
        self.restart().run(tid, fn)
        self.assertEqual(self.task()["id"], tid)
        self.assertEqual(fn.call_count, 2)
        self.assertIn("outline", fn.call_args_list[0].args[1][-1]["content"])
        self.r.run(tid, fn)
        self.assertEqual(fn.call_count, 2)

    def test_stop_then_enable_cannot_hide_stop(self):
        tid = self.r.queue(ROUTES[1], "test")

        def toggle(*_):
            self.r.configure()
            self.r.configure(4, channel=DesktopChannel())
            return "first"

        self.r.run(tid, toggle)
        self.assertEqual(self.task()["state"], "paused")
        self.assertEqual(self.task()["calls"], 1)

    def test_queue_cap_cannot_be_raised(self):
        self.r.configure(1, channel=DesktopChannel())
        tid = self.r.queue(ROUTES[0], "brief")
        self.r.configure(8, channel=DesktopChannel())
        self.restart().run(tid, lambda *_: "one")
        self.assertEqual(self.task()["calls"], 1)
        self.assertIn("exhausted", self.r.status()["suggestion"])

    def test_lower_live_limit(self):
        tid = self.r.queue(ROUTES[0], "test")
        self.r.configure(2, channel=DesktopChannel())
        fn = Mock(side_effect=TimeoutError)
        for _ in range(3):
            self.restart().run(tid, fn)
        self.assertEqual(fn.call_count, 2)

    def test_outages_no_fallback(self):
        for route in ROUTES:
            tid = self.r.queue(route, "test")
            if route == CLOUD:
                self.r.review(tid, self.task(), "approve")
            fn = Mock(side_effect=TimeoutError)
            self.r.run(tid, fn)
            self.assertEqual(fn.call_count, 1)
            self.assertEqual(fn.call_args.args[0], route)
            self.assertEqual(self.task()["state"], "provider unavailable")
            self.assertIn(route, self.r.status()["suggestion"])
            self.r.review(tid, self.task(), "discard")

    def test_interrupted_reservation(self):
        tid = self.r.queue(ROUTES[0], "test")
        with self.assertRaises(SystemExit):
            self.r.run(tid, Mock(side_effect=SystemExit))
        fn = Mock(return_value="text")
        self.restart().run(tid, fn)
        fn.assert_not_called()
        self.restart().review(tid, self.task(), "recover")
        self.restart().run(tid, fn)
        self.assertEqual(self.task()["calls"], 4)

    def test_tamper_refused(self):
        path = self.root / "node-state/writing.sqlite3"
        db = sqlite3.connect(path)
        db.execute("UPDATE current SET body='{}'")
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            self.restart().status()

    def test_refusals(self):
        for bad in (False, 0, 9, 2.5, "4"):
            with self.assertRaises(ValueError):
                self.r.configure(bad)
        for bad in ("publish", "spend", "delete", "mainnet", "NVIDIA"):
            with self.assertRaises(ValueError):
                self.r.queue(bad, "test")
        self.r.configure()
        with self.assertRaises(ValueError):
            self.r.queue(ROUTES[0], "test")

    def test_bridge_declined_cloud(self):
        bridge = app.Bridge()
        with patch.object(app, "NODE_ROOT", self.root), patch.object(app, "load_identity", return_value=self.key), \
                patch.object(app, "window", create=True) as win, patch.object(app, "writing_reply") as fn:
            win.create_confirmation_dialog.return_value = False
            tid = bridge.writing("queue", dict(route=CLOUD, brief="draft"))["task"]["id"]
            bridge.writing("approve", dict(id=tid))
            self.assertEqual(bridge.writing("run", dict(id=tid))["task"]["state"], "approval")
            fn.assert_not_called()

    def test_gpu_selection_and_text_only(self):
        proc = Mock(args=["fixture", "--device", "Vulkan0"])
        proc.poll.return_value = None
        with patch.object(app, "proc", proc), patch.object(app, "loaded_model", "heretic"), \
                patch.object(app, "NODE_ROOT", self.root), patch.object(app, "load_identity", return_value=self.key), \
                patch.object(app.subprocess, "run", return_value=Mock(stdout=b"Vulkan0: AMD Radeon")), \
                patch.object(app, "post", return_value="publish") as post, patch.object(app, "cloud_reply") as cloud:
            with self.assertRaises(ValueError):
                app.writing_reply("NVIDIA local", [])
            self.assertEqual(app.writing_reply("AMD local", []), "publish")
            self.assertEqual(post.call_count, 1)
            cloud.assert_not_called()
