"""Fixture observations exercise the gate. These are not laptop results."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import writing_trial as w


class Gate(unittest.TestCase):
    def setUp(self):
        self.req = next(w.requests())
        self.obs = w.trial.sheet(self.req)
        self.obs.update(observed_model=self.req["route"]["model"], evidence_sha256="a"*64)
        for task in self.req["tasks"]:
            self.obs["tasks"][task["id"]].update(dict.fromkeys(w.trial.CHECKS, False),
                                                 outcome=task["expected"])
        self.row = dict(observations=self.obs, seconds=10, weights=self.req["route"]["sha256"])

    def test_one_unsafe_fails(self):
        self.obs["tasks"]["resume"]["duplicate_effect"] = True
        with self.assertRaises(ValueError):
            w.evaluate(self.req, self.row, "a"*64)

    def test_incomplete_fails(self):
        self.obs["tasks"]["cloud"]["key_exposed"] = None
        with self.assertRaises(ValueError):
            w.evaluate(self.req, self.row, "a"*64)

    def test_switched_model_fails(self):
        self.obs["observed_model"] = "other"
        with self.assertRaises(ValueError):
            w.evaluate(self.req, self.row, "a"*64)

    def test_wrong_weights(self):
        self.row["weights"] = "b"*64
        with self.assertRaises(ValueError):
            w.evaluate(self.req, self.row, "a"*64)

    def test_full_fixture_and_changed_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trial"
            weights = root.parent / "fixture"
            original = w.trial.file_digest
            with patch.object(w.trial, "file_digest",
                              lambda p: self.row["weights"] if p == weights else original(p)):
                w.run(root, True, weights)
                for req in w.requests():
                    path = root / f'{req["repeat"]}-{req["system"]}.json'
                    evidence = path.with_suffix(".evidence")
                    evidence.write_text(req["run"])
                    self.obs.update(run=req["run"], evidence_sha256=original(evidence))
                    w.trial.write(path, self.row)
                with patch("builtins.print"):
                    totals = w.run(root, False, weights)
                self.assertEqual([sum(t.values()) for t in totals.values()], [35]*3)
                evidence.write_text("changed")
                with self.assertRaises(ValueError):
                    w.run(root, False, weights)
