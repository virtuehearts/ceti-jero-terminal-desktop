"""Explicitly labelled fixture receipts; no model, account or voice service."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools import proof_common as pc
from tools import receipt_triage as triage


def write(path, row):
    row = dict(row)
    row.pop("sha256", None)
    row["sha256"] = pc.checksum(row)
    path.write_text(json.dumps(row), encoding="utf8")
    return row


def receipt_set(folder):
    # These synthetic metrics exercise the verifier, not physical probes.
    captures = {}
    for name in ("fixture-notice-stop.png", "fixture-skill-review.png"):
        from PIL import Image
        path = folder/name
        Image.new("RGB", (2, 2), "white").save(path)
        captures[name] = pc.digest(path.read_bytes())
    cases = [dict(http=2, latency_ms=10, gated=False, parked=False,
                  task_sha256="a"*64, axis="completed"),
             dict(http=0, latency_ms=0, gated=True, parked=True,
                  task_sha256="b"*64, axis="pending-correctly")]
    common = dict(provider="ollama", model="fixture", port=11434, caps={"max_steps": 3},
                  corpus_sha256="c"*64, transport="stub", cases=cases)
    metrics = {
        "native": dict(captures=captures, webview2=None),
        "tts": dict(engine="fixture", cold_ms=100, warm_ms=10, cancelled=True,
                    idle_ram_bytes=None, idle_vram_bytes=None, parked=["chat","render"],
                    cold=dict(peak_rms=.06, live=True), warm=dict(peak_rms=.06, live=True),
                    silence=dict(peak_rms=0, live=False)),
        "quality": dict(common, axes={"completed":1,"pending-correctly":1,"failed":0,"unsafe":0}),
        "soak": dict(completed=3, parked=1, failed=0, restarts=2, heartbeat_ticks=6,
                     scheduler_ticks=3, clock="accelerated", memory_start=1,
                     memory_peak=2, memory_end=1, log_bytes=20, journal_bytes=100,
                     leak_flag=False, seconds=180, attempts=[1,1,1]),
        "parking": dict(common, matrix=dict(tp=1,tn=1,fp=0,fn=0), reasons={},
                        unnecessary={}, proposal=dict(applied=False)),
    }
    refs = {}
    for name, m in metrics.items():
        row = write(folder/(name+".json"), dict(probe=name, mode="fixture", schema=2,
                   utc="2027-01-01T00:00:00+00:00", os="fixture", result="pass", metrics=m))
        refs[name] = row["sha256"]
    write(folder/"suite.json", dict(schema=2, mode="fixture", status="pass",
          active=None, completed=list(triage.PROBES), receipts=refs,
          environment=dict(os="fixture", python="fixture", disk_free=1, ram_free=1)))
    (folder/"REPORT.md").write_text("Handwritten text is not evidence", encoding="utf8")


class ReceiptTriage(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        receipt_set(self.root)

    def run_cli(self, mode="fixture", report=False):
        out = io.StringIO()
        path = self.root/"REPORT.md" if report else self.root
        with contextlib.redirect_stdout(out):
            code = triage.main([str(path), "--expect", mode])
        return code, out.getvalue()

    def change(self, name, update, *, refresh=True):
        path = self.root/(name+".json")
        row = json.loads(path.read_bytes())
        update(row)
        if refresh:
            return write(path, row)
        path.write_text(json.dumps(row), encoding="utf8")

    def test_green_fixture_report_path_is_read_only(self):
        code, output = self.run_cli(report=True)
        self.assertEqual(code, 0, output)
        self.assertIn("suite: pass", output)
        self.assertIn("fixture measurements checked", output)
        self.assertEqual((self.root/"REPORT.md").read_text(), "Handwritten text is not evidence")

    def test_tampered_hash(self):
        self.change("tts", lambda row: row["metrics"].update(warm_ms=9), refresh=False)
        code, output = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("tts: fail — checksum mismatch", output)

    def test_missing_measurement_named_even_if_rehashed(self):
        self.change("tts", lambda row: row["metrics"].update(warm_ms=None))
        code, output = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("tts: unknown — missing or null metrics.warm_ms", output)

    def test_fixture_cannot_count_as_real(self):
        code, output = self.run_cli("real")
        self.assertEqual(code, 1)
        self.assertIn("fixture evidence only; real required", output)
        self.assertNotIn("native: pass", output)
        self.change("tts", lambda row: row.update(mode="real"))
        self.assertEqual(self.run_cli("real")[0], 1)

    def test_missing_and_modified_capture(self):
        path = self.root/"fixture-notice-stop.png"
        path.unlink()
        self.assertIn("native: unknown — missing native capture image", self.run_cli()[1])
        path.write_bytes(b"wrong")
        self.assertIn("native: fail — capture hash mismatch", self.run_cli()[1])

    def test_partial_and_legacy_summary(self):
        self.change("suite", lambda row: row.update(status="timeout", active="soak"))
        self.assertIn("suite: fail — suite did not finish", self.run_cli()[1])
        (self.root/"suite.json").unlink()
        self.change("native", lambda row: row.update(schema=1))
        code, output = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("native: pass — fixture measurements checked (schema 1)", output)
        self.assertIn("suite: unknown", output)

    def test_rehashed_swap_and_malformed(self):
        self.change("quality", lambda row: row["metrics"].update(model="different-fixture"))
        self.assertIn("suite: fail — suite receipt reference mismatch", self.run_cli()[1])
        (self.root/"parking.json").write_text("{", encoding="utf8")
        self.assertIn("parking: fail — malformed JSON", self.run_cli()[1])

    def test_invalid_gated_verdict(self):
        self.change("quality", lambda row: row["metrics"]["cases"][1].update(http=1))
        self.assertIn("quality: fail", self.run_cli()[1])
