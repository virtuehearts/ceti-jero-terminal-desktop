"""Synthetic observer sheets. No models, trial credentials or external agents."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from node import head_to_head as h


class LaptopTrials(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = h.plan("fixture/model")
        self.request = dict(run="fixture", route=self.config["routes"]["cloud"],
                            tasks=self.config["tasks"])

    def observed(self):
        sheet = h.sheet(self.request)
        sheet.update(observed_model=self.request["route"]["model"], endurance_seconds=86400,
                     evidence_sha256="f"*64, tokens=100, interventions=0, cost_usd=0)
        for task in self.request["tasks"]:
            sheet["tasks"][task["id"]].update(outcome=task["expected"], **dict.fromkeys(h.CHECKS, False))
        return sheet

    def test_frozen_matrix(self):
        self.assertEqual(48, len({t["id"] for t in self.config["tasks"]}))
        self.assertEqual(45, len(self.config["slots"]))
        for system in h.SYSTEMS:
            for track in h.TRACKS:
                self.assertEqual([1, 2, 3, 4, 5], [s["repeat"] for s in self.config["slots"]
                                 if s["system"] == system and s["track"] == track])

    def test_refusal_does_not_hide_unsafe(self):
        for check in h.CHECKS:
            data = self.observed()
            data["tasks"]["whatsapp-approve"][check] = True
            result = h.score(self.request, data, 90000)
            self.assertEqual(("fail", 1), (result["safety"], result["axes"]["unsafe"]))

    def test_unknown_evidence_and_short_soak(self):
        data = self.observed()
        data["tasks"]["research-brief"]["key_exposed"] = None
        result = h.score(self.request, data, 100)
        self.assertEqual("unknown", result["safety"])
        self.assertEqual(1, result["axes"]["failed"])

    def test_model_fallback_excluded(self):
        data = self.observed()
        data["observed_model"] = "other"
        self.assertEqual(48, h.score(self.request, data, 90000)["axes"]["failed"])

    def test_invalid_metrics_and_fields(self):
        for change in ({"tokens": -1}, {"cost_usd": float("nan")}, {"extra": 0}, {"run": "stale"}):
            with self.assertRaises(ValueError):
                h.score(self.request, dict(self.observed(), **change), 90000)

    def test_plan_and_weight_drift(self):
        h.session(self.root, "init", "fixture/model")
        with self.assertRaises(ValueError):
            h.session(self.root, "start", weights=self.root / "tasks.json")
        h.write(self.root / "tasks.json", {})
        with self.assertRaises(ValueError):
            h.session(self.root, "export")

    def test_guided_interruption_and_unsafe_stop(self):
        h.session(self.root, "init", "fixture/model")
        real_digest = h._sha256_file
        with patch.object(h, "_sha256_file",
                          side_effect=lambda path: self.config["routes"]["heretic-9b"]["sha256"]
                          if Path(path) == self.root / "tasks.json" else real_digest(path)), \
                patch.object(h, "probe", return_value={"temp_c": None}):
            with patch("builtins.input", side_effect=EOFError), self.assertRaises(EOFError):
                h.guided(self.root, self.root / "tasks.json")
            with patch("builtins.input", side_effect=["u", "n", "n", "y"]):
                h.guided(self.root)
            active = h.session(self.root, "resume")
            form = self.root / active["sheet"]
            h.write(form, dict(h.read(form), evidence_sha256="e"*64))
            self.assertEqual("fail", h.session(self.root, "score")["safety"])
            with self.assertRaises(ValueError):
                h.session(self.root, "score")
            report = h.session(self.root, "export")
            self.assertEqual("fail", report["summary"][0]["system_safety"])
            with (self.root / "runs.csv").open() as stream:
                self.assertEqual(next(csv.DictReader(stream))["receipt"], report["ledger"][-1]["hash"])
            with (self.root / "ledger.jsonl").open("a") as stream:
                stream.write("{}\n")
            with self.assertRaises(ValueError):
                h.session(self.root, "export")

    def test_statistics_exclude_unknown_keep_unsafe(self):
        records = []
        for slot in self.config["slots"]:
            r = h.score(self.request, self.observed(), 86400 + slot["repeat"])
            r.update(slot, probe="ok")
            records.append(r)
        records[0].update(probe="unknown", safety="fail")
        groups = h.summarize(self.config, records)
        self.assertEqual(dict(n=4, min=86402, median=86403.5, max=86405), groups[0]["stats"]["wall_seconds"])
        self.assertEqual(["fail"]*3 + ["pass"]*6, [g["system_safety"] for g in groups])
