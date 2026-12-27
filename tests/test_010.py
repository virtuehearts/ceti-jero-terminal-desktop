"""0.10: review resolution, governor, planner v2, benchmark, soak,
stricter-policy pending approval path."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import benchmark, governor, planner, recovery, review, soak
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport


def jobs_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,"
               "kind TEXT,body TEXT,options TEXT,due REAL,repeat INTEGER,"
               "state TEXT,note TEXT DEFAULT '',attempt TEXT)")
    return db


class ReviewResolution(unittest.TestCase):
    def setUp(self):
        self.db = jobs_db()
        self.db.execute(
            "INSERT INTO jobs(kind,body,options,due,repeat,state,note) "
            "VALUES('image','a cat','{}',0,0,'review','crash uncertain')")

    def test_owner_mark_done_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.jsonl")
            out = review.resolve(self.db, 1, "mark_done",
                                 owner_local=True, ledger=ledger)
            self.assertEqual(out["action"], "mark_done")
            state = self.db.execute(
                "SELECT state FROM jobs WHERE id=1").fetchone()[0]
            self.assertEqual(state, "done")
            self.assertTrue(ledger.verify()[0])

    def test_remote_refused(self):
        with self.assertRaises(review.ReviewRefused):
            review.resolve(self.db, 1, "mark_done", owner_local=False)

    def test_resubmit_fresh_row_original_superseded(self):
        out = review.resolve(self.db, 1, "resubmit", owner_local=True)
        self.assertEqual(out["new_job"], 2)
        rows = {r["id"]: dict(r) for r in
                self.db.execute("SELECT * FROM jobs")}
        self.assertEqual(rows[1]["state"], "cancelled")
        self.assertEqual(rows[2]["state"], "queued")
        self.assertIsNone(rows[2]["attempt"])  # fresh envelope/nonce

    def test_non_review_refused(self):
        self.db.execute("UPDATE jobs SET state='done' WHERE id=1")
        with self.assertRaises(review.ReviewRefused):
            review.resolve(self.db, 1, "cancel", owner_local=True)


class Governor(unittest.TestCase):
    def test_parse_full(self):
        gpu = governor.parse_nvidia_smi_full("5000, 6144, 90, 72, 95.5")
        self.assertEqual(gpu["temp_c"], 72)
        self.assertEqual(gpu["power_w"], 95.5)

    def test_hot_pauses_and_hysteresis(self):
        hot = {"gpu": {"temp_c": 90, "power_w": 90}, "on_battery": False}
        self.assertTrue(governor.decide(hot, hour=14)["pause_renders"])
        warm = {"gpu": {"temp_c": 80, "power_w": 90}, "on_battery": False}
        self.assertFalse(governor.decide(warm, hour=14)["pause_renders"])
        self.assertTrue(governor.decide(
            warm, hour=14, was_paused=True)["pause_renders"])

    def test_battery_pauses_chat_max(self):
        d = governor.decide({"gpu": None, "on_battery": True,
                             "battery_pct": 60}, hour=14)
        self.assertTrue(d["pause_renders"])
        self.assertEqual(d["preset"], "chat-max")

    def test_unknown_never_invented(self):
        d = governor.decide({"gpu": None, "on_battery": None}, hour=14)
        self.assertFalse(d["pause_renders"])
        self.assertIsNone(d["temp_c"])
        self.assertIn("unknown", " ".join(d["reasons"]))

    def test_night_render_max(self):
        d = governor.decide({"gpu": {"temp_c": 50, "power_w": 40},
                             "on_battery": False}, hour=2)
        self.assertEqual(d["preset"], "render-max")


class PlannerV2(unittest.TestCase):
    def test_model_draft_validated_and_capped(self):
        draft = [{"step": "a", "job_type": "render_batch",
                  "payload": {"images": 4, "api_key": "x"},
                  "cost": {"images": 9999}},
                 {"step": "b", "job_type": "research",
                  "payload": {"topic": "t"}, "cost": {"minutes": 10},
                  "depends_on": ["a"]}]
        specs, source, problems = planner.plan_v2(
            {"kind": "research", "topic": "t"}, draft)
        self.assertEqual(source, "model")
        self.assertEqual(specs[0]["cost"]["images"], 128)
        self.assertNotIn("api_key", specs[0]["payload"])

    def test_bad_draft_falls_back_templates(self):
        specs, source, problems = planner.plan_v2(
            {"kind": "research", "topic": "t"},
            [{"step": "x", "job_type": "publish_everything"}])
        self.assertEqual(source, "template")
        self.assertTrue(problems)

    def test_replan_bounded(self):
        specs, _, _ = planner.plan_v2({"kind": "game", "topic": "ch1"})
        out, note = planner.replan_failed(specs, "draft")
        self.assertEqual(len(out), 3)  # draft + dependents
        out, note = planner.replan_failed(specs, "draft", replans_done=2)
        self.assertEqual(out, [])


class BenchmarkSoak(unittest.TestCase):
    def test_dry_suite_honest_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = Identity.load_or_create(root / "identity.dat")
            dispatch = SignedDispatch(
                identity, RepoTransport(root),
                ledger=Ledger(root / "node-state/ledger.jsonl"))
            report = benchmark.run_suite(dispatch, mode="dry",
                                         ledger=dispatch.ledger)
            self.assertEqual(report["total"], 11)
            self.assertIn("not a Hermes", report["claim"])
            self.assertTrue(dispatch.ledger.verify()[0])

    def test_soak_bounded(self):
        checks = soak.run_soak(days=7)
        self.assertTrue(checks["passed"])
        self.assertEqual(checks["heartbeat_count"], 336)
        self.assertIn("simulation", checks["claim"])


class PendingApprovalPath(unittest.TestCase):
    def test_stricter_policy_pending_then_owner_approve(self):
        """Recovered job above auto parks pending; owner signed
        decision lets resume execute exactly once."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = Identity.load_or_create(root / "identity.dat")
            bus = RepoTransport(root)
            ledger = Ledger(root / "node-state/ledger.jsonl")
            dispatch = SignedDispatch(identity, bus, ledger=ledger)
            # research 30min is auto; force stricter via policy cap
            dispatch.policy = json.loads(json.dumps(dispatch.policy))
            row = {"id": 1, "kind": "research", "body": "topic",
                   "options": "{}", "attempt": None, "repeat": 0}
            # Tighten: make research minutes cap tiny via cost check —
            # use vm without local action instead (mya tier).
            row = {"id": 1, "kind": "vm", "body": "code",
                   "options": json.dumps({"seconds": 3600}),
                   "attempt": None, "repeat": 0}
            with self.assertRaises(recovery.PendingApproval) as ctx:
                recovery.prepare(dispatch, row)
            job = ctx.exception.job
            from node import envelope as signed
            decision = signed.make_decision(
                identity, job, "approve", "jero",
                reason="local owner pending review")
            ran = []
            name = recovery.resume(
                dispatch, row, [job, decision],
                lambda env: ran.append(1) or {"name": "QEMU-x.md"})
            self.assertEqual(name, "QEMU-x.md")
            self.assertEqual(len(ran), 1)


if __name__ == "__main__":
    unittest.main()
