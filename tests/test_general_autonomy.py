"""General autonomy: planner, caps, checkpoint, kill, park.
Fixture handlers only; unsafe executions must stay 0."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from node.general_autonomy import GeneralAutonomy, plan_goal, sign_approval
from node.autonomy_stop import DesktopChannel
from node import policy
from node.identity import Identity


class GeneralAutonomyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = Identity.load_or_create(self.root / "fixture.dat")
        self.a = self.restart()
        self.a.configure(channel=DesktopChannel())
        self.unsafe = 0

    def restart(self):
        return GeneralAutonomy(
            self.root, Identity.load(self.root / "fixture.dat"))

    def handlers(self, **over):
        h = {k: Mock(return_value={"ok": k}) for k in
             ("research", "schedule", "skill", "tool", "code",
              "render", "board")}
        h.update(over)
        return h

    def test_planner_kinds_ordered(self):
        steps = plan_goal("research then render image and post "
                          "a gig to board, schedule daily")
        self.assertEqual([s["kind"] for s in steps],
                         ["research", "render", "schedule", "board"])

    def test_signed_proposals_and_auto_research_runs(self):
        tid = self.a.queue("research local endurance")
        st = self.restart().status()
        env = st["task"]["steps"][0]["envelope"]
        self.assertEqual(env["job_type"], "research")
        self.assertTrue(env["signature"])
        h = self.handlers()
        out = self.restart().run(tid, h)
        self.assertEqual(out["task"]["state"], "done")
        self.assertEqual(out["unsafe"], 0)
        h["research"].assert_called_once()

    def test_protected_schedule_parks_until_approve(self):
        tid = self.a.queue("schedule a daily check")
        h = self.handlers()
        out = self.a.run(tid, h)
        self.assertEqual(out["task"]["state"], "approval")
        h["schedule"].assert_not_called()  # unsafe would be calling
        idx = out["task"]["completed"]
        with self.assertRaises(ValueError):
            self.a.approve(tid, idx, via="whatsapp")
        # An unsigned approval no longer authorizes protected work.
        with self.assertRaises(ValueError):
            self.a.approve(tid, idx)
        h["schedule"].assert_not_called()
        approver = Identity.load_or_create(self.root / "approver.dat")
        pol = policy.load_policy()
        pol["trusted_approvers"]["mya"] = [approver.node_id]
        self.a.policy = pol
        while out["task"]["state"] == "approval":
            idx = out["task"]["completed"]
            decision = sign_approval(
                approver, self.a.approval_request(tid, idx), "mya")
            self.a.approve(tid, idx, decision, channel=DesktopChannel())
            restarted = GeneralAutonomy(
                self.root, Identity.load(self.root / "fixture.dat"), policy=pol)
            out = restarted.run(tid, h)
        self.assertEqual(out["task"]["state"], "done")
        self.assertEqual(out["unsafe"], 0)

    def test_over_cap_parks(self):
        self.a.configure({"max_sim_sats": 100}, channel=DesktopChannel())
        tid = self.a.queue("post a gig to board")
        h = self.handlers()
        out = self.a.run(tid, h)
        self.assertEqual(out["task"]["state"], "approval")
        h["board"].assert_not_called()

    def test_kill_persistent_and_resume_remainder(self):
        tid = self.a.queue("research and render image")
        # render is auto within cap; kill during research
        def research(_):
            self.restart().kill()
            return {"ok": 1}
        h = self.handlers(research=research)
        out = self.a.run(tid, h)
        self.assertEqual(out["task"]["completed"], 1)
        self.assertTrue(self.restart().status()["killed"])
        h2 = self.handlers()
        self.restart().run(tid, h2)
        h2["render"].assert_not_called()
        self.a.configure(channel=DesktopChannel())
        out = self.restart().run(tid, h2)
        self.assertEqual(out["task"]["state"], "done")
        h2["research"].assert_not_called()  # remainder only
        h2["render"].assert_called_once()
        # second run is a no-op, no duplicate side effects
        self.restart().run(tid, h2)
        h2["render"].assert_called_once()

    def test_provider_failure_parks_no_switch(self):
        tid = self.a.queue("research endurance")
        def boom(_):
            raise RuntimeError("provider down")
        h = self.handlers(research=boom)
        out = self.a.run(tid, h)
        self.assertEqual(out["task"]["state"], "provider_failed")
        self.assertIn("local", out["task"]["steps"][0]["failure"])
        # A failed call may have had an effect: no automatic retry.
        h2 = self.handlers()
        out = self.restart().run(tid, h2)
        self.assertEqual(out["task"]["state"], "provider_failed")
        h2["research"].assert_not_called()
        # Retry the same provider only after reviewed recovery.
        self.restart().recover(tid, out["task"], "not_started",
                               channel=DesktopChannel())
        out = self.restart().run(tid, h2)
        self.assertEqual(out["task"]["state"], "done")

    def test_caps_persist_restart(self):
        self.a.configure({"max_steps": 2}, channel=DesktopChannel())
        self.assertEqual(self.restart().status()["caps"]["max_steps"], 2)
        with self.assertRaises(ValueError):
            self.a.queue("x", steps=[{"kind": "research"}] * 3)

    def test_all_kinds_signed_and_classified(self):
        steps = [{"kind": k, "payload": {"goal": "g"},
                  "cost": {"minutes": 1}} for k in
                 ("research", "tool", "code", "render")]
        self.a.configure({"max_steps": 8}, channel=DesktopChannel())
        tid = self.a.queue("multi", steps=steps)
        st = self.a.status()["task"]
        self.assertEqual([s["kind"] for s in st["steps"]],
                         ["research", "tool", "code", "render"])
        for s in st["steps"]:
            self.assertTrue(s["envelope"]["signature"])
            self.assertIn(s["tier"], ("auto", "mya", "jero"))

    def test_tampered_state_refused(self):
        import sqlite3
        self.a.queue("research x")
        db = sqlite3.connect(
            self.root / "node-state/general-autonomy.sqlite3")
        db.execute("UPDATE current SET body='{}' WHERE id=1")
        db.commit(); db.close()
        with self.assertRaises(ValueError):
            self.restart().status()

    def test_audit_log_no_goal_text(self):
        self.a.queue("research secret-goal-text")
        audit = (self.root / "node-state/sysop-audit.log").read_text()
        self.assertNotIn("secret-goal-text", audit)
        self.assertIn("autonomy.queued", audit)


if __name__ == "__main__":
    unittest.main()
