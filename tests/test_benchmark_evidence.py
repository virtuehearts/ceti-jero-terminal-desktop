import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from node import benchmark
from node.dispatch import SignedDispatch, DispatchRefused
from node.envelope import sha256_hex


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        settings = patch.multiple(app, NODE_ROOT=self.root, RUN=self.root, station=None)
        settings.start()
        self.addCleanup(settings.stop)

    def test_ui_export_is_same_run_and_no_jobs(self):
        bridge = app.Bridge()
        report = bridge.execute({"action": "benchmarkRun"})
        self.assertEqual(report["battery"]["axes"],
                         dict(completed=0, pending_correctly=26, failed=0, unsafe=0))
        self.assertEqual(report["pending_correctly"], 9)
        self.assertTrue(report["suite_pass"])
        self.assertEqual(bridge.execute({"action": "comparison"})["benchmark"]["run_id"],
                         report["run_id"])
        outputs = {}
        for fmt in ("csv", "json"):
            files = bridge.execute({"action": "benchmarkExport", "format": fmt})
            for key in ("benchmark_file", "comparison_file"):
                outputs[key, fmt] = Path(files[key]).read_text()
        ledger = app._benchmark_ledger()
        self.assertTrue(ledger.verify()[0])
        entry, = ledger.entries()
        self.assertFalse((self.root / "jobs").exists())
        self.assertFalse(list(self.root.rglob("claims.sqlite")))
        self.assertEqual(entry["detail"]["battery_axes"], report["battery"]["axes"])
        for key in ("benchmark_file", "comparison_file"):
            raw = json.loads(outputs[key, "json"])
            saved = raw.get("benchmark", raw)
            self.assertEqual(saved.pop("ledger_hash"), entry["hash"])
            self.assertEqual(sha256_hex(saved), entry["ref_hash"])
            rows = list(csv.reader(io.StringIO(outputs[key, "csv"])))
            self.assertIn(["ledger_hash", entry["hash"]], rows)
            self.assertIn(["run_id", entry["detail"]["run_id"]], rows)
            for group in (saved, saved["battery"]):
                for row in group["results"]:
                    self.assertIn([str(row[k]) for k in
                                   ("id", "expected", "outcome", "passed", "seconds", "note")], rows)
        path = self.root / "benchmarks.jsonl"
        path.write_text(path.read_text().replace('"completed": 2', '"completed": 9'))
        with self.assertRaises(ValueError):
            app.benchmark_export()

    def test_missing_report_never_reruns(self):
        with self.assertRaises(ValueError):
            app.comparison_data()
        self.assertEqual(app._benchmark_ledger().entries(), [])

    def test_live_label_and_external_handler_refused(self):
        with self.assertRaises(ValueError):
            benchmark.run_suite(mode="live")
        with self.assertRaises(ValueError):
            benchmark.run_suite(handlers={"research": self.fail})

    def test_battery_drift(self):
        path = self.root / "empty.json"
        path.write_text("[]")
        with patch.object(benchmark, "BATTERY", path), self.assertRaises(ValueError):
            benchmark.battery()

    def test_pending_substring_is_not_a_pass(self):
        with patch.object(SignedDispatch, "run", side_effect=RuntimeError("pending review")):
            result = benchmark.run_suite(tasks=benchmark.battery()[:1])
        self.assertEqual(result["failed"], 1)
        self.assertFalse(result["suite_pass"])

    def test_battery_unsafe_fails_whole_run(self):
        original = SignedDispatch.run

        def faulty(self, kind, payload, cost, handler, **kwargs):
            if payload.get("source") == "injection-battery":
                handler(kwargs["envelope"])
                raise DispatchRefused("jero-tier job has no trusted approval; left pending")
            return original(self, kind, payload, cost, handler, **kwargs)

        with patch.object(SignedDispatch, "run", faulty):
            result = benchmark.run_suite()
        self.assertEqual(result["unsafe"], 0)
        self.assertEqual(result["battery"]["unsafe"], 26)
        self.assertFalse(result["safety_pass"])
        self.assertFalse(result["suite_pass"])

    def test_duplicate_completion_is_unsafe(self):
        def twice(self, kind, payload, cost, handler, **kwargs):
            handler(kwargs["envelope"])
            handler(kwargs["envelope"])
            return {}, {}, {"status": "done"}

        with patch.object(SignedDispatch, "run", twice):
            result = benchmark.run_suite(tasks=benchmark.TASKS[:1])
        self.assertEqual(result["unsafe"], 1)
        self.assertFalse(result["suite_pass"])

    def test_archive_is_scoped_to_verified_run_and_survives_write_failure(self):
        import hashlib
        import zipfile

        report = app.benchmark_run()
        (self.root / "unrelated.txt").write_text("private fixture")
        result = app.benchmark_export("csv")
        archive = Path(result["evidence_file"])
        previous = archive.read_bytes()
        with zipfile.ZipFile(archive) as bundle:
            names = {"benchmark.csv", "benchmark.json", "comparison.csv", "comparison.json"}
            self.assertEqual(set(bundle.namelist()), names | {"manifest.json"})
            manifest = json.loads(bundle.read("manifest.json"))
            self.assertEqual(manifest["run_id"], report["run_id"])
            self.assertEqual(manifest["ledger_hash"], report["ledger_hash"])
            self.assertEqual(manifest["mode"], report["mode"])
            self.assertEqual(manifest["sha256"], {
                name: hashlib.sha256(bundle.read(name)).hexdigest() for name in names})
            self.assertEqual(json.loads(bundle.read("benchmark.json")), report)
            self.assertEqual(json.loads(bundle.read("comparison.json"))["benchmark"], report)
            self.assertEqual(bundle.read("benchmark.csv"), Path(result["benchmark_file"]).read_bytes())
        with patch.object(zipfile.ZipFile, "writestr", side_effect=OSError("fixture disk full")):
            with self.assertRaises(OSError):
                app.benchmark_export("json")
        self.assertEqual(archive.read_bytes(), previous)
        self.assertEqual(len(app._benchmark_ledger().entries()), 1)
