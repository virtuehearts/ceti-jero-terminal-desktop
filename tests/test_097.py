"""0.9.7 persistent loop wiring tests."""

import json
import tempfile
import unittest
from pathlib import Path

from node import heartbeat as hb
from node import loop as loop_mod
from node import scheduler as scheduler_mod
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport

NOW = 1_800_000_000


class LoopCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("AGENT.md", "MEMORY.md", "HEARTBEAT.md"):
            (self.root / name).write_text(f"# {name}\n", "utf-8")
        self.identity = Identity(12345)
        self.transport = RepoTransport(self.root)
        self.ledger = Ledger(self.root / "node-state" / "ledger.jsonl")
        self.voice = []
        self.notifier = loop_mod.Notifier(
            voice=lambda e, t: self.voice.append((e, t)),
            whatsapp=lambda t: None, min_gap=0)
        self.sched = scheduler_mod.Scheduler(
            self.root / "node-state" / "schedules.json")
        self.loop = loop_mod.PersistentLoop(
            self.root, self.identity, self.transport,
            ledger=self.ledger, scheduler=self.sched,
            notifier=self.notifier, heartbeat_interval=1800,
            clock=lambda: NOW)

    def tearDown(self):
        loop_mod.PersistentLoop.release(self.loop)
        self.tmp.cleanup()


class HeartbeatWiringTests(LoopCase):
    def test_tick_writes_heartbeat_and_respects_interval(self):
        report = self.loop.tick(now=NOW, force_beat=True)
        self.assertIsNotNone(report["heartbeat"])
        record = hb.HeartbeatStore(
            self.root / "node-state" / "heartbeat.json").load()
        self.assertEqual(record["ts"], NOW)
        # Inside interval: no second beat.
        report2 = self.loop.tick(now=NOW + 60)
        self.assertIsNone(report2["heartbeat"])
        # After interval: beats again.
        report3 = self.loop.tick(now=NOW + 1801)
        self.assertIsNotNone(report3["heartbeat"])

    def test_dry_run_mutates_nothing(self):
        self.sched.add(scheduler_mod.make_schedule(
            "probe", "interval",
            {"job_type": "research",
             "payload": {"topic": "x", "minutes": 5},
             "cost": {"minutes": 5}},
            every_seconds=60, now=NOW - 3600))
        report = self.loop.tick(now=NOW, dry_run=True, force_beat=True)
        self.assertEqual(len(report["due_schedules"]), 1)
        self.assertFalse(
            (self.root / "node-state" / "heartbeat.json").exists())
        self.assertEqual(self.transport.proposals(), [])
        self.assertFalse((self.root / "memory").exists())
        self.assertEqual(self.voice, [])
        # Scheduler not advanced.
        reloaded = scheduler_mod.Scheduler(
            self.root / "node-state" / "schedules.json")
        self.assertIsNone(reloaded.schedules[0]["last_run"])

    def test_single_instance_guard(self):
        self.assertTrue(loop_mod.PersistentLoop.acquire(self.loop))
        other = loop_mod.PersistentLoop(
            self.root, self.identity, self.transport)
        self.assertFalse(loop_mod.PersistentLoop.acquire(other))
        loop_mod.PersistentLoop.release(self.loop)
        self.assertTrue(loop_mod.PersistentLoop.acquire(other))
        loop_mod.PersistentLoop.release(other)


class SchedulerProposalTests(LoopCase):
    def test_due_schedule_proposes_signed_pending_protected(self):
        # Publish is Jero-tier: proposed, never self-approved.
        self.sched.add(scheduler_mod.make_schedule(
            "post", "interval",
            {"job_type": "publish", "payload": {"channel": "x"},
             "cost": {}},
            every_seconds=3600, now=NOW - 7200))
        report = self.loop.tick(now=NOW, force_beat=True)
        self.assertEqual(len(report["proposed"]), 1)
        self.assertEqual(report["proposed"][0]["tier"], "jero")
        self.assertTrue(report["proposed"][0]["pending_approval"])
        proposals = self.transport.proposals()
        self.assertEqual(len(proposals), 1)
        self.assertEqual(self.transport.decisions(), [])
        # Missed runs collapsed into one proposal.
        self.assertEqual(
            proposals[0]["payload"]["missed_collapsed"], 2)
        # Schedule fired notification is material.
        self.assertTrue(any(e == "schedule_fired"
                            for e, _ in self.voice))

    def test_goal_plans_signed_proposals(self):
        report = self.loop.tick(
            now=NOW, force_beat=True,
            goal={"kind": "research", "topic": "plants",
                  "minutes": 10})
        self.assertEqual(len(report["planned"]), 1)
        self.assertEqual(len(self.transport.proposals()), 1)


class NotifyTests(LoopCase):
    def test_material_only_dedupe_rate_limit(self):
        n = loop_mod.Notifier(
            voice=lambda e, t: self.voice.append((e, t)),
            min_gap=60, max_per_hour=2)
        self.assertFalse(n.notify("chatter", "hi", now=NOW)["sent"])
        self.assertTrue(n.notify("job_done", "done", now=NOW)["sent"])
        self.assertFalse(
            n.notify("job_done", "done", now=NOW + 3600)["sent"])
        self.assertFalse(
            n.notify("job_failed", "bad", now=NOW + 10)["sent"])
        self.assertTrue(
            n.notify("job_failed", "bad", now=NOW + 61)["sent"])
        self.assertFalse(n.notify(
            "job_review", "check", now=NOW + 122)["sent"])

    def test_whatsapp_not_paired_honest(self):
        result = self.notifier.notify("job_done", "done", now=NOW)
        self.assertTrue(result["sent"])
        self.assertEqual(result["whatsapp"], "not paired")
        self.assertTrue(result["voice"])

    def test_job_outcome_notifies_and_memories(self):
        self.loop.job_outcome(7, "review", "check output", now=NOW)
        self.assertTrue(any("Job 7 review" in t for _, t in self.voice))
        daily = list((self.root / "memory").glob("*.md"))
        self.assertEqual(len(daily), 1)
        self.assertIn("Job 7 review", daily[0].read_text("utf-8"))


class MemoryTests(LoopCase):
    def test_daily_append_and_embed_queue(self):
        writer = loop_mod.MemoryWriter(self.root)
        path = writer.append("first note", now=NOW)
        writer.append("second note", now=NOW + 60)
        text = path.read_text("utf-8")
        self.assertIn("first note", text)
        self.assertIn("second note", text)
        queue = (self.root / "node-state" / "embed-queue.jsonl")
        lines = queue.read_text("utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["text"], "first note")

    def test_embed_callback_and_promotion_suggestion(self):
        embedded = []
        writer = loop_mod.MemoryWriter(
            self.root, embed=embedded.append)
        writer.append("embedded note", now=NOW)
        self.assertEqual(embedded, ["embedded note"])
        curated_before = (self.root / "MEMORY.md").read_text("utf-8")
        writer.suggest_promotion("promote this", now=NOW)
        self.assertEqual(
            (self.root / "MEMORY.md").read_text("utf-8"),
            curated_before)
        suggestions = (self.root / "memory"
                       / "promotion-suggestions.md").read_text("utf-8")
        self.assertIn("not promoted", suggestions)


class PackingTests(unittest.TestCase):
    def test_render_batch_first_cpu_backfill(self):
        rows = [{"id": 1, "kind": "research"},
                {"id": 2, "kind": "image"},
                {"id": 3, "kind": "image"},
                {"id": 4, "kind": "vm"}]
        packed = loop_mod.order_station_jobs(rows)
        self.assertEqual(packed["order"][:2], [2, 3])
        self.assertEqual(set(packed["order"][2:]), {1, 4})

    def test_chat_preempts_flag(self):
        packed = loop_mod.order_station_jobs(
            [{"id": 1, "kind": "image"}], chat_waiting=True)
        self.assertTrue(packed["chat_preempts_between_images"])
        self.assertEqual(packed["order"], [1])


if __name__ == "__main__":
    unittest.main()
