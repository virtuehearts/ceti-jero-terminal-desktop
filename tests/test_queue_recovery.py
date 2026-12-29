"""Real process exits and SQLite restart. Only the guest is a file fixture."""
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import envelope
from node.dispatch import SignedDispatch, DispatchRefused
from node.executor import Executor, Refused
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport


def worker(root, stop):
    import app
    import core
    app.NODE_ROOT = app.RUN = app.WORK = root
    s = app.station = core.Station(app, root / "profile")
    if stop:
        s.control(dict(cmd="add", kind="vm", items=["fixture"],
                       whpx=True, lang="python", seconds=300))
    for stage in ("proposal", "decision", "result"):
        if stage == stop:
            original = getattr(RepoTransport, "put_" + stage)

            def interrupt(bus, record):
                original(bus, record)
                os._exit(73)

            setattr(RepoTransport, "put_" + stage, interrupt)

    def guest(*args):
        if stop == "before_effect":
            os._exit(73)
        with (root / "effects").open("a") as f:
            f.write("once\n")
        if stop == "handler":
            os._exit(73)
        return {"rc": 0, "text": "fixture output"}

    app.chamber.execute = guest
    s.once()
    (root / "state").write_text(json.dumps(s.listing()["jobs"][0]))


class QueueCrash(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bus = RepoTransport(self.root)
        self.ledger = Ledger(self.root / "node-state/ledger.jsonl")

    def launch(self, stop=""):
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()),
                                str(self.root), stop], cwd=ROOT,
                               capture_output=True, timeout=35)
        self.assertEqual(child.returncode, 73 if stop else 0, child.stderr[-500:])
        if not stop:
            return json.loads((self.root / "state").read_text())

    def check_restart(self, stage):
        self.launch(stage)
        job, = self.bus.proposals()
        before = self.bus.decisions()
        row = self.launch()
        self.assertEqual(row, self.launch())
        self.assertEqual(self.bus.proposals(), [job])
        decision, = self.bus.decisions()
        if before:
            self.assertEqual(before, [decision])
        self.assertTrue(envelope.verify_decision(decision, job)[0])
        self.assertEqual((self.root / "effects").read_text(), "once\n")
        self.assertTrue(self.ledger.verify()[0])
        kinds = [e["kind"] for e in self.ledger.entries()]
        if stage == "handler":
            self.assertEqual(row["state"], "review")
            self.assertEqual(self.bus.results(), [])
            self.assertEqual(kinds, ["proposal", "decision"])
        else:
            self.assertEqual(row["state"], "done", row)
            self.assertTrue((self.root / row["note"]).is_file())
            self.assertEqual(kinds, ["proposal", "decision", "result"])
            result, = self.bus.results()
            self.assertEqual(result["result_hash"], self.ledger.entries()[-1]["ref_hash"])

    def test_proposal(self):
        self.check_restart("proposal")

    def test_approval(self):
        self.check_restart("decision")

    def test_handler_after_effect(self):
        self.check_restart("handler")

    def test_result_before_ledger(self):
        self.check_restart("result")

    def test_crash_before_effect_is_not_invented_success(self):
        self.launch("before_effect")
        self.assertEqual(self.launch()["state"], "review")
        self.assertFalse((self.root / "effects").exists())
        self.assertFalse(self.bus.results())

    def test_ledger_after_recovery(self):
        self.launch("result")
        self.assertEqual(self.launch()["state"], "done")
        path = self.ledger.path
        self.assertTrue(self.ledger.verify()[0])
        path.write_text(path.read_text().replace("done", "failed"))
        self.assertFalse(self.ledger.verify()[0])
        with path.open("a") as stream:
            stream.write("{")
        self.assertFalse(self.ledger.verify()[0])

    def test_tamper(self):
        self.launch("decision")
        path = self.ledger.path
        path.write_text(path.read_text().replace("proposal", "changed"))
        self.assertEqual(self.launch()["state"], "review")
        self.assertFalse(self.ledger.verify()[0])
        self.assertFalse((self.root / "effects").exists())

    def test_changed_result(self):
        self.launch("result")
        r, = self.bus.results()
        r["detail"]["name"] = "wrong"
        self.bus.put_result(r)
        self.assertEqual(self.launch()["state"], "review")
        self.assertEqual((self.root / "effects").read_text(), "once\n")

    def test_missing_approval_never_recreated(self):
        # 0.10: parks pending owner approval (not review-forever);
        # approval is still never recreated silently.
        self.launch("proposal")
        with closing(sqlite3.connect(next(self.root.glob("*.sqlite")))) as db, db:
            db.execute("UPDATE jobs SET attempt=NULL")
        self.assertEqual(self.launch()["state"], "pending")
        self.assertFalse(self.bus.decisions())
        self.assertFalse((self.root / "effects").exists())

    def test_options_changed_after_approval(self):
        self.launch("decision")
        with closing(sqlite3.connect(next(self.root.glob("*.sqlite")))) as db, db:
            db.execute("UPDATE jobs SET body='different'")
        self.assertEqual(self.launch()["state"], "review")
        self.assertFalse((self.root / "effects").exists())

    def test_cross_path_nonce(self):
        actor = Identity.load_or_create(self.root / "profile.dat")
        d = SignedDispatch(actor, self.bus)
        first = envelope.make_envelope(actor, "research", {"topic": "a"})
        other = envelope.make_envelope(actor, "research", {"topic": "b"}, nonce=first["nonce"])
        calls = []
        handler = lambda job: calls.append(job) or {}
        d.run("research", first["payload"], {}, handler, envelope=first)
        with self.assertRaises(DispatchRefused):
            d.run("research", first["payload"], {}, handler, envelope=first)
        with self.assertRaises(Refused):
            Executor(actor, self.bus, dry_run=False,
                     handlers={"research": handler}).execute(other)
        self.assertEqual(calls, [first])


if __name__ == "__main__":
    worker(Path(sys.argv[1]), sys.argv[2])
