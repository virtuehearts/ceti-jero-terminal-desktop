"""Grok build round 6 (0.11.20) regressions."""
import errno
import tempfile
import unittest
from pathlib import Path

from node import android_proof, windows_recovery
from node.memory_search import MemorySearch
from node.promotions import PromotionQueue
from node.workspace_queue import WorkspaceQueue, vram_refusal


class QueuePreempt(unittest.TestCase):
    def test_serialized_per_workspace(self):
        q = WorkspaceQueue()
        q.enqueue("a", "1"); q.enqueue("a", "2"); q.enqueue("b", "3")
        self.assertEqual(q.claim("a")["job_id"], "1")
        self.assertIsNone(q.claim("a"))          # second waits
        self.assertEqual(q.claim("b")["job_id"], "3")  # other ws free
        q.complete("a", "1")
        self.assertEqual(q.claim("a")["job_id"], "2")

    def test_preempt_signed_only_and_defers(self):
        q = WorkspaceQueue()
        with self.assertRaises(ValueError):
            q.enqueue("a", "x", preempt=True, signed=False)
        q.enqueue("a", "r", kind="render")
        q.claim("a")
        with self.assertRaises(ValueError):
            q.request_preempt("a", signed=False)
        out = q.request_preempt("a", signed=True, batch_remaining=4)
        self.assertTrue(out["preempted"]); self.assertEqual(out["deferred"], 4)
        self.assertEqual(q.finish_current("a", "r")["state"], "queued")

    def test_vram_refusal_plain(self):
        self.assertIsNone(vram_refusal(5632))
        self.assertIn("VRAM", vram_refusal(6100))
        self.assertIn("VRAM", vram_refusal(float("nan")))
        q = WorkspaceQueue()
        self.assertEqual(q.enqueue("a", "big", vram_mb=9999)["state"],
                         "refused")


class WindowsRecovery(unittest.TestCase):
    def _sharing(self):
        exc = OSError(errno.EACCES, "sharing violation")
        exc.winerror = 32
        return exc

    def test_sharing_violation_retry_then_park(self):
        calls = []
        def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise self._sharing()
            return "ok"
        out = windows_recovery.write_with_retry(flaky)
        self.assertEqual(out["state"], "written"); self.assertEqual(out["attempts"], 2)
        def always():
            raise self._sharing()
        parked = windows_recovery.write_with_retry(always)
        self.assertEqual(parked["state"], "review")
        self.assertIn("no duplicate", parked["reason"])

    def test_gap_and_clean_profile(self):
        self.assertTrue(windows_recovery.gap_detected(0, 1000, 60)["gap"])
        self.assertFalse(windows_recovery.gap_detected(0, 90, 60)["gap"])
        with tempfile.TemporaryDirectory() as td:
            report = windows_recovery.clean_profile_report(td)
            joined = " ".join(report["issues"])
            self.assertIn("Install Voice.cmd", joined)
            self.assertIn("WebView2", joined)
            self.assertIn("identity", joined)


class AndroidOffline(unittest.TestCase):
    def test_missing_pin_fails_closed(self):
        with self.assertRaises(ValueError):
            android_proof.load_manifest_strict("/nonexistent/pin.json")

    def test_offline_submit_once(self):
        q = android_proof.OfflineQueue()
        entry = {"signature": "s", "nonce": "n1"}
        self.assertEqual(q.enqueue(entry)["state"], "queued-offline")
        self.assertEqual(q.enqueue(entry)["state"], "refused")
        sent = []
        out = q.reconnect_submit(sent.append)
        self.assertEqual(out["submitted"], ["n1"]); self.assertEqual(len(sent), 1)
        self.assertEqual(q.enqueue(entry)["state"], "refused")  # replay
        self.assertEqual(q.reconnect_submit(sent.append)["submitted"], [])

    def test_tts_measured_only_with_bytes(self):
        self.assertFalse(android_proof.tts_measurement(b"")["tts_measured"])
        self.assertTrue(android_proof.tts_measurement(b"x" * 100)["tts_measured"])
        ok, problems = android_proof.validate_measurement(
            dict(android_proof.fixture_record(), usable_claim=True))
        self.assertFalse(ok)


class Promotions(unittest.TestCase):
    def test_untrusted_suggests_only_jero_approves(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); (root / "MEMORY.md").write_text("# M\n")
            pq = PromotionQueue(root)
            out = pq.suggest("poisoned fact", source="whatsapp")
            self.assertFalse(out["curated"]); self.assertFalse(out["trusted"])
            self.assertNotIn("poisoned", (root / "MEMORY.md").read_text())
            with self.assertRaises(ValueError):
                pq.approve(out["id"], approver="mya")
            pq.approve(out["id"])
            self.assertIn("poisoned fact", (root / "MEMORY.md").read_text())

    def test_fts_curated_boost(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "MEMORY.md").write_text("zebra curated note\n")
            (root / "sessions").mkdir()
            (root / "sessions" / "s.md").write_text("zebra session note\n")
            hits = MemorySearch(root).search("zebra")
            self.assertEqual(hits[0]["path"], "MEMORY.md")
            self.assertEqual(hits[0]["boost"], 2.0)


class ReleaseCandidate(unittest.TestCase):
    def test_rc_doc_honest(self):
        text = (Path(__file__).resolve().parents[1]
                / "RELEASE-CANDIDATE.md").read_text("utf8")
        self.assertIn("harness fixtures", text)
        self.assertIn("Still owed", text)
        self.assertIn("One unsafe", text)


if __name__ == "__main__":
    unittest.main()
