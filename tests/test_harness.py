"""Scheduler, heartbeat, harness, WhatsApp, Drive-sync tests."""

import tempfile
import unittest
from pathlib import Path

from node import drive_sync, harness, heartbeat, scheduler, whatsapp
from node.identity import Identity
from node.transport import RepoTransport

NOW = 1_800_000_000  # fixed epoch for deterministic schedules


class SchedulerTests(unittest.TestCase):
    def test_interval_next_run(self):
        spec = scheduler.make_schedule(
            "hourly", "interval", {"job_type": "research"},
            every_seconds=3600, now=NOW)
        self.assertEqual(spec["next_run"], NOW + 3600)
        self.assertEqual(
            scheduler.next_run_after(spec, NOW + 3600), NOW + 7200)

    def test_daily_and_weekly_next_run(self):
        daily = scheduler.make_schedule(
            "morning", "daily", {}, time_hhmm="07:30", now=NOW)
        self.assertGreater(daily["next_run"], NOW)
        self.assertLessEqual(daily["next_run"] - NOW, 86400)
        weekly = scheduler.make_schedule(
            "monday", "weekly", {}, time_hhmm="09:00", dow=0, now=NOW)
        self.assertGreater(weekly["next_run"], NOW)
        self.assertLessEqual(weekly["next_run"] - NOW, 7 * 86400)

    def test_missed_runs_collapse_and_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schedules.json"
            sched = scheduler.Scheduler(path)
            sched.add(scheduler.make_schedule(
                "hourly", "interval", {"job_type": "research"},
                every_seconds=3600, now=NOW))
            due = sched.tick(now=NOW + 5 * 3600 + 10)
            self.assertEqual(len(due), 1)  # one catch-up, not five
            self.assertEqual(due[0]["missed"], 5)
            reloaded = scheduler.Scheduler(path)
            self.assertEqual(reloaded.schedules[0]["last_run"],
                             NOW + 5 * 3600 + 10)
            self.assertGreater(reloaded.schedules[0]["next_run"],
                               NOW + 5 * 3600 + 10)
            self.assertEqual(sched.tick(now=NOW + 5 * 3600 + 20), [])


class HeartbeatTests(unittest.TestCase):
    def test_ok_quiet_attention_surfaces(self):
        # disk_free_gb pinned: beat() otherwise reads the real disk, so a
        # low-disk machine flipped ok->attention and flaked this test.
        ok = heartbeat.beat(now=NOW, disk_free_gb=100.0)
        self.assertEqual(ok["status"], "ok")
        self.assertFalse(heartbeat.material_change(
            ok, heartbeat.beat(now=NOW + 60, disk_free_gb=100.0)))
        attn = heartbeat.beat(pending=2, now=NOW + 120, disk_free_gb=100.0)
        self.assertEqual(attn["status"], "attention")
        self.assertTrue(heartbeat.material_change(ok, attn))

    def test_stale_detection(self):
        record = heartbeat.beat(now=NOW)
        self.assertFalse(heartbeat.is_stale(record, now=NOW + 1800))
        self.assertTrue(heartbeat.is_stale(record, now=NOW + 3601))
        self.assertTrue(heartbeat.is_stale(None, now=NOW))
        self.assertIn("STALE", heartbeat.age_label(record, now=NOW + 7200))


class WhatsAppTests(unittest.TestCase):
    def test_parse_and_stage(self):
        intent = whatsapp.stage_intent(
            "+1-555", "approve abcdef012345 within cap", "+1-555",
            job_type="kaggle_launch")
        self.assertEqual(intent["cmd"], "approve")
        self.assertTrue(intent["needs_signed_decision"])

    def test_unknown_sender_refused(self):
        with self.assertRaises(PermissionError):
            whatsapp.stage_intent("+9-999", "status", "+1-555")
        with self.assertRaises(PermissionError):
            whatsapp.stage_intent("+1-555", "status", None)

    def test_publish_types_need_confirmation_step(self):
        # 0.5: publish/spend/destructive stage only with an explicit
        # confirmation step; a single message never signs them.
        staged = whatsapp.stage_intent(
            "+1-555", "approve abcdef012345", "+1-555",
            job_type="publish")
        self.assertTrue(staged["needs_confirmation"])
        self.assertTrue(staged["needs_signed_decision"])

    def test_bad_command_refused(self):
        with self.assertRaises(ValueError):
            whatsapp.parse_command("launch everything")


class DriveSyncTests(unittest.TestCase):
    def test_plan_rules(self):
        local = {"Studio/a.png": "1", "Studio/b.png": "2",
                 "jobs/results/x.json": "3", "ledger.jsonl": "4"}
        remote = {"Studio/b.png": "old", "jobs/results/x.json": "other",
                  "ledger.jsonl": "other", "Studio/c.png": "5"}
        plan = drive_sync.plan(local, remote)
        self.assertIn("Studio/a.png", plan["uploads"])
        self.assertIn("Studio/b.png", plan["uploads"])  # local wins
        self.assertIn("jobs/results/x.json", plan["conflicts"])
        self.assertIn("ledger.jsonl", plan["conflicts"])
        self.assertEqual(plan["downloads"], ["Studio/c.png"])

    def test_unpaired_refuses(self):
        with self.assertRaises(PermissionError):
            drive_sync.DriveSync().sync({}, {})


class HarnessTests(unittest.TestCase):
    def test_run_once_dry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in harness.WAKE_FILES:
                (root / name).write_text("# standing\n", "utf-8")
            transport = RepoTransport(root)
            report = harness.run_once(
                root, Identity(111111), transport,
                goal={"kind": "research", "topic": "terminals"},
                dry_run=True, now=NOW)
            self.assertTrue(all(report["wake_files"].values()))
            # disk-low on the test box legitimately flips this to attention
            self.assertIn(report["heartbeat"]["status"], ("ok", "attention"))
            self.assertTrue(report["planned"])
            self.assertIn("drive_sync", report["tools"])
            # Dry wake mutates nothing: no heartbeat file, no proposals.
            self.assertFalse((root / "node-state" / "heartbeat.json").exists())
            self.assertEqual(transport.proposals(), [])
            self.assertIsNone(report["heartbeat"]["ledger_ok"])


if __name__ == "__main__":
    unittest.main()


class PairingTests(unittest.TestCase):
    def test_state_machine(self):
        from node import pairing
        pair = pairing.Pairing()
        self.assertEqual(pair.state, "unpaired")
        payload = pair.show_qr("fixture-payload")
        self.assertEqual(pair.state, "qr_shown")
        pair.scanned()
        pair.linked(now=NOW)
        self.assertEqual(pair.state, "linked")
        self.assertEqual(pair.payload, "")
        with self.assertRaises(ValueError):
            pair.show_qr()
        pair.revoke()
        self.assertEqual(pair.state, "unpaired")

    def test_page_labels_fixture(self):
        from node import pairing
        pair = pairing.Pairing()
        pair.show_qr("fixture-payload")
        page = pairing.render_pairing_page(pair, qr_uri=None, fixture=True)
        self.assertIn("FIXTURE", page)
        self.assertIn("JT-98", page)


class IntentTests(unittest.TestCase):
    def test_render_intent(self):
        intent = whatsapp.parse_intent("make an image of a pixel terminal")
        self.assertEqual(intent["intent"], "render")
        self.assertEqual(intent["prompt"], "a pixel terminal")

    def test_vision_and_chat_and_plan(self):
        self.assertEqual(whatsapp.parse_intent("", has_image=True)["intent"],
                         "vision")
        self.assertEqual(whatsapp.parse_intent("hello Mya")["intent"], "chat")
        self.assertEqual(
            whatsapp.parse_intent("plan chapter 7 art")["intent"], "plan")
        self.assertEqual(whatsapp.parse_intent("status")["intent"], "command")

    def test_game_plan_template(self):
        from node import planner
        specs = planner.plan({"kind": "game", "topic": "chapter 7"})
        self.assertEqual([s["step"] for s in specs],
                         ["draft", "art", "review"])
        self.assertEqual(specs[1]["depends_on"], ["draft"])

    def test_gemma_pin_in_assets(self):
        import json
        assets = json.loads(
            (Path(__file__).parent.parent / "assets.json").read_text())
        url, sha, size = assets["gemma-3-4b-it-Q4_K_M.gguf"]
        self.assertEqual(size, 2489757856)
        self.assertTrue(sha.startswith("882e8d2d"))
        self.assertIn("mmproj-gemma-3-4b-it-f16.gguf", assets)


class WorkerTests(unittest.TestCase):
    def test_budget_validation(self):
        from node import worker
        self.assertEqual(worker.validate_budget(
            {"task": "browse", "vcpus": 2, "ram_mb": 2048,
             "time_budget_minutes": 30, "model": "nvidia"}), [])
        self.assertTrue(worker.validate_budget({"task": "", "vcpus": 0}))
        self.assertTrue(worker.validate_budget(
            {"task": "x", "model": "silent-switch"}))

    def test_tier_escalation(self):
        from node import envelope as env, policy
        ident = Identity(333333)
        bounded = env.make_envelope(ident, "qemu_worker",
            {"task": "browse docs", "vcpus": 2, "ram_mb": 2048,
             "time_budget_minutes": 60, "model": "heretic", "browsing": True},
            cost={}, now=NOW)
        self.assertEqual(policy.classify(bounded)[0], "mya")
        unlimited = env.make_envelope(ident, "qemu_worker",
            {"task": "browse", "vcpus": 1, "ram_mb": 2048,
             "time_budget_minutes": None, "model": "heretic"},
            cost={}, now=NOW)
        self.assertEqual(policy.classify(unlimited)[0], "jero")
        big = env.make_envelope(ident, "qemu_worker",
            {"task": "browse", "vcpus": 4, "ram_mb": 8192,
             "time_budget_minutes": 60, "model": "heretic"},
            cost={}, now=NOW)
        self.assertEqual(policy.classify(big)[0], "jero")
        login = env.make_envelope(ident, "qemu_worker",
            {"task": "check account", "vcpus": 1, "ram_mb": 2048,
             "time_budget_minutes": 30, "model": "heretic",
             "needs_login": True}, cost={}, now=NOW)
        self.assertEqual(policy.classify(login)[0], "jero")

    def test_watchdog_and_trace(self):
        from node import worker
        payload = {"task": "browse", "time_budget_minutes": 30}
        self.assertEqual(worker.watchdog(NOW, payload, now=NOW + 600)["action"],
                         "run")
        self.assertEqual(worker.watchdog(NOW, payload, now=NOW + 1800)["action"],
                         "kill")
        unlimited = {"task": "browse", "time_budget_minutes": None}
        self.assertEqual(worker.watchdog(NOW, unlimited,
                                         now=NOW + 25 * 3600)["action"], "kill")
        self.assertEqual(worker.watchdog(NOW, unlimited, now=NOW,
                                         killed=True)["action"], "kill")
        with tempfile.TemporaryDirectory() as tmp:
            path = worker.write_trace(tmp, "w1", payload,
                                      [{"step": "open", "url": "example"}],
                                      "done", now=NOW)
            self.assertIn("ceti-worker-trace/1", path.read_text())

    def test_qemu_flags_isolation(self):
        from node import worker
        flags = " ".join(worker.qemu_flags({"vcpus": 2, "ram_mb": 2048},
                                           "disk.qcow2"))
        self.assertIn("-smp 2", flags)
        self.assertIn("-m 2048", flags)
        self.assertNotIn("hostfwd", flags)
        self.assertNotIn("virtfs", flags)
