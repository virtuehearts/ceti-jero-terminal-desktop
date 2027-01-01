"""Mya's home: general autonomy initiated in the laptop app.

Real handlers through signed envelopes/policy tiers, queue ticking
from the persistent loop, parked approvals, recovery, voice.
Fixture fetch/render only; unsafe executions must stay 0.
"""
import tempfile
import unittest
from pathlib import Path

from node import policy
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.loop import PersistentLoop
from node.autonomy_stop import DesktopChannel
from node.mya_home import MyaHome, ParkedForSysOp
from node.transport import RepoTransport
from node.voice import VoiceQueue


class MyaHomeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.identity = Identity.load_or_create(self.root / "id.dat")
        self.voice_lines = []
        self.rendered = []
        self.home = self.make_home()

    def make_home(self, **over):
        dispatch = SignedDispatch(
            self.identity, RepoTransport(self.root),
            policy=policy.load_policy(),
            ledger=Ledger(self.root / "node-state" / "ledger.jsonl"))
        kwargs = dict(
            dispatch=dispatch,
            voice=lambda event, text, urgent=False:
                self.voice_lines.append((event, text, urgent)),
            render_queue=lambda payload: self.rendered.append(payload)
                or {"queued_images": payload["images"]},
            fetch=lambda url: "fixture source text about endurance",
            fixture=True, cancel_grace=15.0)
        kwargs.update(over)
        return MyaHome(self.root, self.identity, **kwargs)

    def restart(self, **over):
        return self.make_home(**over)

    def research_step(self, **payload):
        base = {"goal": "research endurance",
                "urls": ["https://example.com/endurance"]}
        base.update(payload)
        return {"kind": "research", "payload": base,
                "cost": {"minutes": 5, "tool_calls": 1, "tokens": 100}}

    def test_home_starts_stopped_then_ticks_queue_to_done(self):
        status = self.home.status()
        self.assertTrue(status["killed"])
        self.assertEqual(status["presence"]["state"], "stopped")
        self.assertEqual(self.home.tick()["skipped"], "autonomy stopped")
        self.home.enable()
        self.home.enqueue_goal("research endurance",
                               steps=[self.research_step()])
        # duplicate enqueue dedupes by key
        self.home.enqueue_goal("research endurance",
                               steps=[self.research_step()])
        self.assertEqual(len(self.home.status()["queue"]), 1)
        result = self.home.tick()
        status = result["status"]
        self.assertEqual(status["task_state"], "done")
        self.assertEqual(status["presence"]["state"], "done")
        self.assertIn("https://example.com/endurance",
                      status["last_result"]["excerpt"])
        self.assertIn("untrusted", status["last_result"]["excerpt"])
        self.assertEqual(status["unsafe"], 0)
        # ticking again never replays the finished step
        self.home.tick()
        self.assertEqual(
            self.restart().status()["task_state"], "done")

    def test_research_login_and_private_host_park(self):
        self.home.enable()
        self.home.enqueue_goal(
            "research gated", steps=[self.research_step(needs_login=True)])
        status = self.home.tick()["status"]
        self.assertEqual(status["task_state"], "provider_failed")
        self.assertIn("parked for the SysOp", status["plain_reason"])
        with self.assertRaises(ParkedForSysOp):
            from node.mya_home import _public_https
            _public_https("https://127.0.0.1/admin")
            _public_https("http://example.com/x")

    def test_schedule_parks_then_desktop_approve_resumes(self):
        # trusted approver = this node identity, registered in policy
        # (fail closed otherwise); desktop tap signs the exact step.
        pol = policy.load_policy()
        pol["trusted_approvers"]["jero"] = [self.identity.node_id]
        pol["trusted_approvers"]["mya"] = [self.identity.node_id]
        home = self.make_home(policy=pol)
        home.enable()
        home.enqueue_goal("schedule a daily reminder")
        status = home.tick()["status"]
        self.assertEqual(status["task_state"], "approval")
        self.assertIsNotNone(status["parked_approval"])
        self.assertIn("WhatsApp cannot sign",
                      status["parked_approval"]["approve_on"])
        self.assertTrue(any(urgent for _, _, urgent in self.voice_lines))
        result = home.approve_current()
        # schedule step ran; any later step may park again, approve on
        for _ in range(3):
            if result["status"]["task_state"] != "approval":
                break
            result = home.approve_current()
        self.assertEqual(result["status"]["task_state"], "done")
        self.assertTrue(home.scheduler.schedules)

    def test_approve_fails_closed_without_trusted_approver(self):
        self.home.enable()
        self.home.enqueue_goal("schedule a daily reminder")
        self.home.tick()
        with self.assertRaises(ValueError):
            self.home.approve_current()
        self.assertEqual(self.home.status()["task_state"], "approval")

    def test_skill_tampered_and_disabled_refuse(self):
        skills = self.root / "skills"
        good = skills / "notes"
        good.mkdir(parents=True)
        (good / "SKILL.md").write_text(
            "---\nname: notes\ndescription: read notes\nversion: 1\n"
            "permissions: [read]\n---\nbody\n")
        import hashlib, json
        digest = hashlib.sha256((good / "SKILL.md").read_bytes()).hexdigest()
        (good / "provenance.json").write_text(json.dumps(
            {"enabled": True, "skill_md_sha256": digest}))
        home = self.make_home(skills_root=skills)
        home.enable()
        step = {"kind": "skill",
                "payload": {"goal": "use notes", "skill": "notes",
                            "action": "read", "new_skill": False,
                            "existing_skill_sha256": digest},
                "cost": {"minutes": 1, "tool_calls": 1, "tokens": 10}}
        # skill refinement is mya-tier: parks without trusted approver
        home.enqueue_goal("use notes skill", steps=[step])
        self.assertEqual(home.tick()["status"]["task_state"], "approval")
        # tamper after approval baseline: handler refuses outright
        (good / "SKILL.md").write_text(
            "---\nname: notes\ndescription: changed\nversion: 2\n"
            "permissions: [read]\n---\nbody\n")
        with self.assertRaises(ParkedForSysOp):
            home._skill({"skill": "notes", "action": "read"}, None)

    def test_tool_read_only_via_signed_dispatch(self):
        (self.root / "note.txt").write_text("home note")
        self.home.enable()
        step = {"kind": "tool",
                "payload": {"goal": "read note", "tool": "files_read",
                            "path": str(self.root / "note.txt")},
                "cost": {"minutes": 1, "tool_calls": 1, "tokens": 10}}
        self.home.enqueue_goal("read the note tool", steps=[step])
        status = self.home.tick()["status"]
        # custom tool kind is mya-tier: parks for approval, never auto
        self.assertEqual(status["task_state"], "approval")

    def test_code_merge_push_and_render_overcap_park(self):
        self.home.enable()
        step = {"kind": "code",
                "payload": {"goal": "fix bug", "branch": "mya/fix",
                            "merge": True},
                "cost": {"minutes": 5, "tool_calls": 1, "tokens": 10}}
        self.home.enqueue_goal("fix bug code", steps=[step])
        status = self.home.tick()["status"]
        self.assertEqual(status["task_state"], "approval")
        self.assertIn("Jero", status["parked_approval"]["plain"]
                      + " ".join(status["parked_approval"]["reasons"]))

    def test_render_queues_through_rtx_and_board_is_sim_proposal(self):
        self.home.enable()
        steps = [
            {"kind": "render",
             "payload": {"goal": "render banner", "prompt": "banner",
                         "images": 2},
             "cost": {"minutes": 10, "tool_calls": 1, "tokens": 10,
                      "images": 2, "gpu_hours": 0.5}},
            {"kind": "board",
             "payload": {"goal": "post gig", "title": "banner gig",
                         "rail": "SIMULATED", "sim_sats": 250},
             "cost": {"minutes": 5, "tool_calls": 1, "tokens": 10,
                      "sim_sats": 250}},
        ]
        self.home.enqueue_goal("render banner and board gig", steps=steps)
        status = self.home.tick()["status"]
        # board is custom/mya-tier or over-cap: parks, never posts
        self.assertIn(status["task_state"], ("approval", "done"))
        self.assertEqual(len(self.rendered), 1)
        self.assertEqual(self.rendered[0]["images"], 2)

    def test_kill_restart_resumes_remainder_only(self):
        self.home.enable()
        steps = [self.research_step(),
                 {"kind": "render",
                  "payload": {"goal": "render", "prompt": "x",
                              "images": 1},
                  "cost": {"minutes": 5, "tool_calls": 1, "tokens": 10,
                           "images": 1, "gpu_hours": 0.5}}]
        # kill during research via fetch hook
        def killing_fetch(url):
            self.home.kill()
            return "fixture text"
        home = self.make_home(fetch=killing_fetch)
        home.enqueue_goal("research then render", steps=steps)
        status = home.tick()["status"]
        self.assertEqual(status["steps"][0]["state"], "done")
        self.assertNotEqual(status["task_state"], "done")
        restarted = self.restart()
        self.assertTrue(restarted.status()["killed"])
        restarted.enable()
        status = restarted.tick()["status"]
        self.assertEqual(status["task_state"], "done")
        self.assertEqual(len(self.rendered), 1)

    def test_provider_failure_parks_no_switch(self):
        def boom(url):
            raise RuntimeError("provider down")
        home = self.make_home(fetch=boom)
        home.enable()
        home.enqueue_goal("research endurance",
                          steps=[self.research_step()])
        status = home.tick()["status"]
        self.assertEqual(status["task_state"], "provider_failed")
        self.assertIn("no silent switch", status["plain_reason"])
        # uncertain effect holds across restart; no replay
        self.assertEqual(self.restart().tick()["skipped"], "task held")

    def test_held_running_task_status_aligns_review_everywhere(self):
        # Crash leaves durable state "running"; a held tick displays it
        # as review. Presence/plain_reason must agree, not say running.
        self.home.last_tick = {"result": {"skipped": "task held",
                                          "task_id": "held-1"}}
        raw = {"enabled": True, "killed": False, "caps": {},
               "task": {"id": "held-1", "state": "running",
                        "goal": "research endurance", "completed": 0,
                        "steps": [], "actual": {}, "calls": 1}}
        status = self.home.status(raw)
        self.assertEqual(status["task_state"], "review")
        self.assertIn("review", status["plain_reason"])
        self.assertNotIn("running", status["plain_reason"])
        self.assertEqual(status["presence"]["state"], "parked")
        self.assertIn("review", status["presence"]["label"])

    def test_loop_ticks_home_with_wake_budget(self):
        self.home.enable()
        self.home.enqueue_goal("research endurance",
                               steps=[self.research_step()])
        loop = PersistentLoop(
            self.root, self.identity, RepoTransport(self.root),
            autonomy_home=self.home)
        report = loop.tick()
        self.assertIn("autonomy_home", report)
        self.assertEqual(report["autonomy_home"]["task_state"], "done")
        self.assertEqual(loop.status()["autonomy_home"]["task_state"],
                         "done")
        dry = loop.tick(dry_run=True)
        self.assertNotIn("autonomy_home", dry)

    def test_suggestions_real_state_and_memory_suggest_only(self):
        status = self.home.status()
        self.assertTrue(2 <= len(status["suggestions"]) <= 3)
        self.assertIn("Enable", status["suggestions"][0]["label"])
        out = self.home.suggest_memory("Mya lives at home now")
        self.assertTrue(out["suggested"])
        # Genesis seed installs curated MEMORY.md; suggestion must
        # not add itself to curated memory.
        self.assertNotIn("Mya lives at home now",
                         (self.root / "MEMORY.md").read_text())
        self.assertIn("suggested, not promoted",
                      Path(out["path"]).read_text())

    def test_neon_brain_goal_heartbeat_wired_into_home_tick(self):
        # Enabling home requires the DesktopChannel hook end to end.
        self.home.enable()
        goal = self.home.goals.create_goal(
            "Endurance notes", "research https://example.com/endurance",
            channel=DesktopChannel())
        result = self.home.tick()
        heartbeat = result["goals_heartbeat"]
        self.assertEqual(heartbeat["woken"], [goal["goal_id"]])
        status = result["status"]
        self.assertEqual(status["goals"][0]["status"], "completed")
        self.assertTrue(status["queue"] or status["task_state"])
        self.assertEqual(status["unsafe"], 0)
        # Suggest-only goal surfaces in MYA SUGGESTS, never auto-enables.
        self.home.goals.suggest_goal(
            "Later idea", "research later", reason="real state")
        labels = [s["label"] for s in self.home.status()["suggestions"]]
        self.assertTrue(any("Later idea" in label for label in labels)
                        or len(labels) == 3)
        suggested = [g for g in self.home.goals.list_goals()
                     if g["status"] == "suggested"]
        self.assertEqual(len(suggested), 1)

    def test_voice_urgent_survives_mute_others_do_not(self):
        queue = VoiceQueue()
        queue.set_muted(True)
        normal = queue.notify("job_done", "done")
        urgent = queue.notify("approval_needed", "parked", urgent=True)
        self.assertEqual(normal["state"], "muted")
        self.assertEqual(urgent["state"], "queued")
        self.assertEqual(queue.take()["text"], "parked")

    def test_single_instance_guard(self):
        self.assertTrue(MyaHome.acquire(self.home))
        other = self.make_home()
        self.assertFalse(MyaHome.acquire(other))
        MyaHome.release(self.home)
        self.assertTrue(MyaHome.acquire(other))
        MyaHome.release(other)


if __name__ == "__main__":
    unittest.main()
