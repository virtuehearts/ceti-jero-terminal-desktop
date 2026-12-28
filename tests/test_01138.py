"""0.11.38 Grok P0: long-task checkpoint + resume UX.

Kill after step 2 of 5 -> resume proposes only steps 3-5, ledger
shows no duplicate, protected step still escalates to Jero.
"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import envelope as envelope_mod, long_task
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport

HTML = (ROOT / "index.html").read_text("utf-8")
APP = (ROOT / "app.py").read_text("utf-8")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class LongTaskCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.identity = Identity(0xC0FFEE)
        self.transport = RepoTransport(self.root)
        self.ledger = Ledger(self.root / "node-state" / "ledger.jsonl")
        self.steps = [
            {"job_type": "research", "payload": {"topic": "a"},
             "cost": {"minutes": 10}},
            {"job_type": "research", "payload": {"topic": "b"},
             "cost": {"minutes": 10}},
            {"job_type": "render_batch",
             "payload": {"prompt": "dawn", "images": 2},
             "cost": {"images": 2, "gpu_hours": 0.2}},
            {"job_type": "publish", "payload": {"target": "site"},
             "cost": {}},
            {"job_type": "research", "payload": {"topic": "c"},
             "cost": {"minutes": 10}},
        ]
        long_task.create(self.root, "five-step", "Five step task",
                         self.steps)

    def test_kill_after_step2_resume_only_3_to_5(self):
        long_task.record_success(self.root, "five-step", 0,
                                 digest("r1"), ledger=self.ledger)
        out = long_task.record_success(
            self.root, "five-step", 1, digest("r2"),
            ledger=self.ledger)
        self.assertEqual(out["last_completed"]["step"], 2)
        self.assertEqual(out["next_step"]["step"], 3)
        self.assertTrue(out["resumable"])
        # Simulated kill/restart: fresh load from disk only.
        resumed = long_task.resume(
            self.root, "five-step", self.identity, self.transport,
            ledger=self.ledger)
        self.assertEqual([p["step"] for p in resumed["proposed"]],
                         [3, 4, 5])
        proposals = self.transport.proposals()
        self.assertEqual(len(proposals), 3)
        self.assertEqual(
            sorted(p["payload"]["long_task_step"] for p in proposals),
            [2, 3, 4])
        for prop in proposals:
            ok, _ = envelope_mod.verify_envelope(prop)
            self.assertTrue(ok)
        # Protected publish step escalates; nothing approved/run.
        publish = [p for p in resumed["proposed"]
                   if p["job_type"] == "publish"][0]
        self.assertEqual(publish["tier"], "jero")
        self.assertTrue(publish["protected"])
        self.assertTrue(publish["pending_approval"])
        self.assertEqual(self.transport.decisions(), [])
        self.assertEqual(self.transport.results(), [])
        kinds = [e["kind"] for e in self.ledger.entries()]
        self.assertEqual(kinds.count("long_task_checkpoint"), 2)
        self.assertEqual(kinds.count("proposal"), 3)
        ok, _ = self.ledger.verify()
        self.assertTrue(ok)

    def test_duplicate_resume_and_out_of_order_refused(self):
        with self.assertRaises(long_task.LongTaskRefused):
            long_task.record_success(self.root, "five-step", 1,
                                     digest("skip"))
        long_task.record_success(self.root, "five-step", 0,
                                 digest("r1"))
        with self.assertRaises(long_task.LongTaskRefused):
            long_task.record_success(self.root, "five-step", 0,
                                     digest("again"))
        long_task.resume(self.root, "five-step", self.identity,
                         self.transport)
        with self.assertRaises(long_task.LongTaskRefused):
            long_task.resume(self.root, "five-step", self.identity,
                             self.transport)
        self.assertEqual(len(self.transport.proposals()), 4)
        state = long_task.list_tasks(self.root)[0]
        self.assertEqual(state["state"], "resume-proposed")
        self.assertFalse(state["resumable"])

    def test_tampered_checkpoint_disabled(self):
        path = (self.root / "node-state" / "long-tasks"
                / "five-step.json")
        record = json.loads(path.read_text())
        record["steps"][0]["payload"]["topic"] = "evil"
        path.write_text(json.dumps(record))
        state = long_task.list_tasks(self.root)[0]
        self.assertTrue(state["tampered"])
        self.assertFalse(state["resumable"])
        with self.assertRaises(long_task.LongTaskRefused):
            long_task.resume(self.root, "five-step", self.identity,
                             self.transport)

    def test_ui_shows_last_next_and_proposal_only_resume(self):
        self.assertIn('id="longTasksRun"', HTML)
        self.assertIn("LONG TASKS", HTML)
        self.assertIn("last completed", HTML)
        self.assertIn("next step", HTML)
        self.assertIn("RESUME FROM STEP", HTML)
        self.assertIn("proposal only", HTML.lower())
        self.assertIn('"longTasks"', APP)
        self.assertIn('"longTaskResume"', APP)


if __name__ == "__main__":
    unittest.main()
