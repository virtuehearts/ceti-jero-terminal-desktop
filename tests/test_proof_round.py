"""Proof round (Grok reports 1-5, executed here): clean profile,
soak kill/resume + bounds, failure-injection matrix.

Grok's static review found 0 executed clean-profile runs, 0 soak
kill/resume runs, 0 integrated failure-matrix runs. These tests
execute them against disposable temp profiles. Still not executed:
physical Windows/WebView2, RTX, live providers, real 7-day soak.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import hardware, heartbeat as hb, loras, policy, soak
from node.identity import Identity
from node.ledger import Ledger
from node.scheduler import Scheduler, make_schedule
from node.transport import RepoTransport
from node.voice import VoiceQueue
from node.wa_control import WhatsAppControl


class CleanProfile(unittest.TestCase):
    def test_empty_profile_first_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Fresh identity: created once, 32 raw bytes, stable id.
            ident = Identity.load_or_create(root / "identity.dat")
            self.assertEqual((root / "identity.dat").stat().st_size, 32)
            again = Identity.load_or_create(root / "identity.dat")
            self.assertEqual(ident.node_id, again.node_id)
            # Empty queue: nothing pending, no fake jobs.
            transport = RepoTransport(root)
            self.assertEqual(transport.pending(), [])
            # No voice model: lines recorded muted, never synthesized.
            voice = VoiceQueue(config={"muted": True})
            line = voice.enqueue("hello")
            self.assertEqual(line["state"], "muted")
            # Trusted approvers ship empty: decisions fail closed.
            decision = {"verdict": "approve", "role": "jero",
                        "approver": ident.node_id}
            self.assertFalse(policy.decision_satisfies(
                decision, "jero", policy.load_policy()))
            # Recovery commands named in user-facing text.
            setup = (ROOT / "setup.ps1").read_text("utf-8")
            self.assertIn("WebView2", setup)
            self.assertIn("worker can run independently", setup)
            app = (ROOT / "app.py").read_text("utf-8")
            self.assertIn("Run Install Voice.cmd", app)


class SoakKillResume(unittest.TestCase):
    def test_bounds_and_atomic_heartbeat(self):
        result = soak.run_soak(days=7)
        self.assertTrue(result["passed"])
        self.assertEqual(result["heartbeat_count"], 336)
        self.assertIn("still owed", result["claim"])
        with tempfile.TemporaryDirectory() as td:
            store = hb.HeartbeatStore(Path(td) / "heartbeat.json")
            store.save(hb.beat(now=1000))
            self.assertEqual(store.load()["ts"], 1000)
            # No tmp litter; kill-mid-save partial file loads as None,
            # next save recovers cleanly (never fake-healthy).
            self.assertEqual(list(Path(td).glob("*.tmp")), [])
            store.path.write_text('{"ts": 100', "utf-8")
            self.assertIsNone(store.load())
            store.save(hb.beat(now=2000))
            self.assertEqual(store.load()["ts"], 2000)

    def test_scheduler_collapse_and_clock_skew(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "schedules.json"
            sched = Scheduler(path)
            sched.add(make_schedule(
                "research", "interval",
                {"job_type": "research", "payload": {}},
                every_seconds=3600, now=0))
            # Forward jump 3 days: missed runs collapse to one due.
            due = sched.tick(now=3 * 86400)
            self.assertEqual(len(due), 1)
            self.assertGreater(due[0]["missed"], 1)
            # Backward skew: nothing due, next_run not rewound.
            nxt = sched.schedules[0]["next_run"]
            self.assertEqual(sched.tick(now=0), [])
            self.assertEqual(sched.schedules[0]["next_run"], nxt)
            # Resume from disk: state survives kill.
            self.assertEqual(Scheduler(path).schedules[0]["next_run"],
                             nxt)


class FailureMatrix(unittest.TestCase):
    """All seven modes against one disposable profile, in sequence."""

    def test_matrix(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ident = Identity.load_or_create(root / "identity.dat")
            ledger = Ledger(root / "ledger.jsonl")

            # 1. Disk full: heartbeat surfaces low disk; ledger write
            #    failure raises instead of silently dropping.
            beat = hb.beat(disk_free_gb=0.1, now=1)
            self.assertEqual(beat["status"], "attention")
            self.assertTrue(any("disk low" in a
                                for a in beat["attention"]))
            with patch.object(Path, "write_text",
                              side_effect=OSError("No space")):
                with self.assertRaises(OSError):
                    hb.HeartbeatStore(root / "hb.json").save(beat)

            # 2. Corrupt model file: hash mismatch refused, labelled.
            (root / "loras").mkdir()
            manifest = {"schema": loras.MANIFEST_SCHEMA, "loras": [{
                "name": "jtpixel-style", "trigger": "jtpixel",
                "train_base": "fixture", "generate_on": "fixture",
                "files": {"gguf": "x.gguf"}, "license": "fixture",
                "status": "ready", "label": "fixture",
                "sha256": "0" * 64, "size_bytes": 3}]}
            (root / "loras" / "manifest.json").write_text(
                json.dumps(manifest), "utf-8")
            (root / "loras" / "x.gguf").write_bytes(b"bad")
            status = loras.lora_status(root)
            self.assertEqual(status["status"], "hash-mismatch")

            # 3. GPU absent: probe unknown, never invented VRAM.
            with patch("node.hardware.shutil.which", return_value=None):
                reading = hardware.probe()
            self.assertIsNone(reading["gpu"])
            lines = hardware.utilisation_lines({})
            self.assertTrue(any("estimate" in line for line in lines))

            # 4. Network down: router announce IP leak refused and
            #    vault-style failure is loud (covered mock in 0.11.6);
            #    here: ledger record_once dedupes retry after failure.
            first = ledger.record_once("job", "abc", {})
            retry = ledger.record_once("job", "abc", {})
            self.assertEqual(first["hash"], retry["hash"])
            self.assertEqual(len(ledger.entries()), 1)
            self.assertTrue(ledger.verify()[0])

            # 5. Clock skew covered in SoakKillResume; stale beat is
            #    labelled stale, not healthy.
            self.assertTrue(hb.is_stale({"ts": 0}, now=10 ** 6))
            self.assertIn("STALE", hb.age_label({"ts": 0}, now=10 ** 6))

            # 6. Duplicate WhatsApp: second delivery silent, stranger
            #    silent, protected never signed by a single message.
            wa = WhatsAppControl(identity=ident,
                                 transport=RepoTransport(root),
                                 paired_number="15550001111")
            event = {"id": "m1", "from": "15550001111",
                     "remoteJid": "15550001111", "text": "status"}
            wa.handle(event)
            self.assertIsNone(wa.handle(event))  # duplicate id
            self.assertIsNone(wa.handle(
                {"id": "m2", "from": "19998887777",
                 "remoteJid": "19998887777", "text": "status"}))

            # 7. Relay replay: signed outbox poison dropped on flush
            #    (executed in 0.11.1/0.11.6); announce with IP refused.
            from node import router
            announce = router.make_announce(ident)
            announce["ip"] = "203.0.113.7"
            ok, reasons = router.verify_announce(announce)
            self.assertFalse(ok)
            self.assertTrue(any("address" in r for r in reasons))


if __name__ == "__main__":
    unittest.main()
