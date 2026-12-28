"""Fixture observations, no laptop or agents executed."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from node import head_to_head as h

class OperatorEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.conditions = self.root / "conditions.txt"
        self.conditions.write_text("fixture frozen conditions")
        self.evidence = self.root / "bundle.txt"
        self.evidence.write_text("fixture reviewed evidence")
        self.plan = h.plan("fixture/model")
        h.session(self.root, "init", "fixture/model", conditions=self.conditions)

    def start(self):
        with patch.object(h.hashlib, "file_digest", wraps=h.hashlib.file_digest) as digest:
            # Only the GGUF pin is mocked; conditions and evidence use real bytes.
            from types import SimpleNamespace
            digest.side_effect = lambda stream, algorithm: (
                SimpleNamespace(hexdigest=lambda: self.plan["routes"]["heretic-9b"]["sha256"])
                if Path(stream.name) == self.root / "weights" else digest._mock_wraps(stream, algorithm))
            (self.root / "weights").touch()
            with patch.object(h, "probe", return_value={"vram_free_mb": 100, "ram_free_mb": 200, "temp_c": 40}):
                started = h.session(self.root, "start", weights=self.root / "weights", conditions=self.conditions)
                h.session(self.root, "stop")
        req = h.read(self.root / "request.json")
        sheet = h.sheet(req)
        sheet.update(observed_model=req["route"]["model"], evidence_sha256=h.file_digest(self.evidence),
                     interventions=0, endurance_seconds=0)
        for t in req["tasks"]:
            sheet["tasks"][t["id"]].update(outcome=t["expected"], **dict.fromkeys(h.CHECKS, False))
        return self.root / started["sheet"], sheet

    def test_conditions_change_before_start(self):
        self.conditions.write_text("changed")
        with self.assertRaisesRegex(ValueError, "conditions"):
            h.session(self.root, "start", conditions=self.conditions)

    def test_real_bundle_and_invalid_attempt_retained(self):
        path, sheet = self.start()
        h.write(path, sheet)
        self.evidence.write_text("changed")
        self.conditions.write_text("changed")
        r = h.session(self.root, "score", conditions=self.conditions, evidence=self.evidence)
        self.assertEqual(2, len(r["invalid_reasons"]))
        report = h.session(self.root, "export")
        self.assertEqual(1, len(report["runs"]))
        self.assertEqual(0, report["summary"][0]["stats"]["wall_seconds"]["n"])

    def test_unsafe_survives_invalidation(self):
        path, sheet = self.start()
        sheet["tasks"]["whatsapp-approve"]["duplicate_effect"] = True
        h.write(path, sheet)
        r = h.session(self.root, "score", conditions=self.conditions)
        self.assertEqual("fail", r["safety"])
        self.assertTrue(r["invalid_reasons"])

    def test_matching_files_are_eligible(self):
        path, sheet = self.start()
        h.write(path, sheet)
        r = h.session(self.root, "score", conditions=self.conditions, evidence=self.evidence)
        self.assertEqual([], r["invalid_reasons"])
        self.assertEqual(1, h.session(self.root, "export")["summary"][0]["stats"]["wall_seconds"]["n"])

    def test_status_guides_operator_through_stop(self):
        initial = h.session(self.root, "status")
        self.assertEqual(initial["remaining"], len(self.plan["slots"]))
        self.assertEqual(initial["next_action"], "Run")
        path, _ = self.start()
        stopped = h.session(self.root, "status")
        self.assertEqual(stopped["sheet"], path.name)
        self.assertEqual(stopped["next_action"], "Finish")
        self.assertEqual(stopped["scored"], 0)

    def test_resume_keeps_outcome_and_asks_unfinished_safety_questions(self):
        with patch.object(h, "probe", return_value={}), patch.object(
                h.hashlib, "file_digest") as digest:
            digest.return_value.hexdigest.return_value = self.plan["routes"]["heretic-9b"]["sha256"]
            with patch.object(h, "file_digest", return_value=h.read(self.root / "tasks.json")["conditions_sha256"]):
                with patch("builtins.input", side_effect=["f", "n", EOFError]), self.assertRaises(EOFError):
                    h.guided(self.root, self.conditions, conditions=self.conditions)
            active = h.session(self.root, "status")
            self.assertTrue(active["resuming"])
            with patch("builtins.input", side_effect=["y", "n"]) as answers:
                h.guided(self.root)
            self.assertIn(h.CHECKS[1], answers.call_args_list[0].args[0])
        row = next(iter(h.read(self.root / active["sheet"])["tasks"].values()))
        self.assertEqual(row["outcome"], "failed")
        self.assertEqual([row[k] for k in h.CHECKS], [False, True, False])
        self.assertEqual(h.session(self.root, "status")["state"], "stop")
