"""0.11.17 Grok build round 4: human-promoted procedures, wake
budgets + digest, WhatsApp read-only triage, deep health probes,
docs/results truth.

Grok's five notes verified against 0.11.15/0.11.16 and implemented
here. Tiers stay outside the model; WhatsApp never signs protected
work; unknown health stays unknown.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import (envelope as envelope_mod, health_probes, heartbeat,
                 loop as loop_mod, policy as policy_mod, procedures,
                 whatsapp)
from node.identity import Identity
from node.transport import RepoTransport
from node.wa_control import WhatsAppControl
from node.wake_budget import WakeBudget

JERO = "14165550142"
STRANGER = "19995550199"


def event(text, sender=JERO, msg_id="m1"):
    return {"type": "message", "id": msg_id,
            "from": f"{sender}@s.whatsapp.net",
            "remoteJid": f"{sender}@s.whatsapp.net",
            "fromMe": False, "text": text, "hasImage": False,
            "timestamp": 0}


class Procedures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.identity = Identity(0xC0FFEE)
        self.transport = RepoTransport(self.root)
        self.steps = [
            {"job_type": "research",
             "payload": {"topic": "node health"},
             "cost": {"minutes": 30}},
            {"job_type": "render_batch",
             "payload": {"prompt": "terminal dawn", "images": 4},
             "cost": {"images": 4, "gpu_hours": 0.4}},
        ]

    def test_save_hash_and_propose_through_tiers(self):
        record = procedures.save_procedure(
            self.root, "morning-check", self.steps,
            approver_role="mya", source_job_hashes=["abc123"])
        self.assertTrue(record["enabled"])
        self.assertEqual(record["sequence_sha256"],
                         procedures.sequence_hash(self.steps))
        loaded = procedures.load_procedure(self.root, "morning-check")
        self.assertFalse(loaded["tampered"])
        out = procedures.propose_procedure(
            self.root, "morning-check", self.identity, self.transport)
        self.assertEqual(len(out["proposed"]), 2)
        self.assertEqual(len(self.transport.proposals()), 2)
        # Proposing signed proposals only — no decisions exist.
        self.assertEqual(self.transport.decisions(), [])
        for prop in self.transport.proposals():
            ok, _ = envelope_mod.verify_envelope(prop)
            self.assertTrue(ok)
            self.assertEqual(prop["payload"]["procedure"],
                             "morning-check")

    def test_tamper_disables_until_reapproved(self):
        procedures.save_procedure(self.root, "p1", self.steps,
                                  approver_role="mya")
        path = (self.root / "skills" / "procedures" / "p1"
                / "PROCEDURE.json")
        record = json.loads(path.read_text("utf-8"))
        record["steps"][0]["payload"]["topic"] = "something else"
        path.write_text(json.dumps(record), "utf-8")
        loaded = procedures.load_procedure(self.root, "p1")
        self.assertTrue(loaded["tampered"])
        self.assertFalse(loaded["enabled"])
        with self.assertRaises(procedures.ProcedureRefused):
            procedures.propose_procedure(
                self.root, "p1", self.identity, self.transport)
        fixed = procedures.reapprove_procedure(
            self.root, "p1", approver_role="mya")
        self.assertTrue(fixed["enabled"])
        self.assertFalse(fixed["tampered"])

    def test_edit_lands_disabled(self):
        procedures.save_procedure(self.root, "p2", self.steps,
                                  approver_role="mya")
        edited = procedures.edit_procedure(
            self.root, "p2", self.steps[:1])
        self.assertFalse(edited["enabled"])
        self.assertTrue(edited["tampered"])

    def test_protected_step_needs_jero_promotion(self):
        steps = [{"job_type": "publish",
                  "payload": {"target": "x"}, "cost": {}}]
        with self.assertRaises(procedures.ProcedureRefused):
            procedures.save_procedure(self.root, "ship-it", steps,
                                      approver_role="mya")
        record = procedures.save_procedure(
            self.root, "ship-it", steps, approver_role="jero")
        self.assertEqual(record["required_role"], "jero")
        out = procedures.propose_procedure(
            self.root, "ship-it", self.identity, self.transport)
        # Even Jero-promoted, proposing leaves it pending Jero.
        self.assertEqual(out["proposed"][0]["tier"], "jero")
        self.assertTrue(out["proposed"][0]["pending_approval"])
        self.assertEqual(self.transport.decisions(), [])

    def test_secret_and_shape_refusals(self):
        with self.assertRaises(ValueError):
            procedures.save_procedure(
                self.root, "bad",
                [{"job_type": "custom",
                  "payload": {"api_key": "nope"}}],
                approver_role="jero")
        with self.assertRaises(procedures.ProcedureRefused):
            procedures.save_procedure(self.root, "Bad Name",
                                      self.steps, approver_role="jero")
        with self.assertRaises(procedures.ProcedureRefused):
            procedures.save_procedure(self.root, "empty", [],
                                      approver_role="jero")


class WakeBudgets(unittest.TestCase):
    def test_tool_call_cap_stops_and_digests(self):
        budget = WakeBudget("event", clock=lambda: 1000.0)
        for i in range(4):
            self.assertTrue(budget.charge_tool(f"t{i}"))
        self.assertFalse(budget.charge_tool("one-too-many"))
        digest = budget.digest()
        self.assertTrue(digest["budget_exceeded"])
        self.assertEqual(digest["tool_calls"], 4)
        self.assertIn("tool-call", digest["reason_stopped"])

    def test_wall_clock_cap(self):
        now = [0.0]
        budget = WakeBudget("scheduled", clock=lambda: now[0])
        self.assertTrue(budget.charge_tool("first"))
        now[0] = 121.0
        self.assertFalse(budget.charge_tool("late"))
        self.assertIn("wall-clock", budget.digest()["reason_stopped"])

    def test_retry_cap(self):
        budget = WakeBudget("event", clock=lambda: 0.0)
        self.assertTrue(budget.charge_retry("sched:x"))
        self.assertTrue(budget.charge_retry("sched:x"))   # 1 retry
        self.assertFalse(budget.charge_retry("sched:x"))  # capped
        self.assertEqual(budget.digest()["retries_used"], 1)

    def test_loop_tick_digest_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = Identity(0xBEEF)
            transport = RepoTransport(root)

            class Sched:
                def peek_due(self, now=None):
                    return self._due()

                def tick(self, now=None, dry_run=False):
                    return self._due()

                def _due(self):
                    return [{"schedule": f"s{i}", "missed": 1,
                             "job": {"job_type": "research",
                                     "payload": {"topic": f"t{i}"},
                                     "cost": {"minutes": 30}}}
                            for i in range(5)]

                def upcoming(self, limit=5):
                    return []

            loop = loop_mod.PersistentLoop(
                root, identity, transport, scheduler=Sched(),
                clock=lambda: 1_700_000_000)
            report = loop.tick(now=1_700_000_000,
                               budget=WakeBudget(
                                   "event", max_tool_calls=2,
                                   clock=lambda: 1_700_000_000))
            digest = report["wake_digest"]
            self.assertEqual(digest["proposals_staged"], 2)
            self.assertTrue(digest["budget_exceeded"])
            self.assertEqual(len(report["proposed"]), 2)
            self.assertEqual(len(transport.proposals()), 2)
            # Digest persisted for the owner, even on early stop.
            lines = (root / "node-state" / "wake-digests.jsonl") \
                .read_text("utf-8").strip().splitlines()
            self.assertEqual(json.loads(lines[-1])["proposals_staged"],
                             2)


class WhatsAppTriage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.transport = RepoTransport(self.root)
        self.identity = Identity(0xC0FFEE)
        self.policy = policy_mod.load_policy()
        self.control = WhatsAppControl(
            identity=self.identity, transport=self.transport,
            policy=self.policy, paired_number=JERO,
            briefing=lambda: ["Evening, Jero."],
            memory_search=lambda q: [f"note about {q}"],
            logs=lambda: ["loop tick ok", "heartbeat ok"])

    def test_parser_triage_commands(self):
        self.assertEqual(whatsapp.parse_command("memory plants"),
                         {"cmd": "memory", "query": "plants"})
        self.assertEqual(whatsapp.parse_command("logs"),
                         {"cmd": "logs", "arg": ""})
        self.assertEqual(whatsapp.parse_command("draft hello world"),
                         {"cmd": "draft", "text": "hello world"})
        parsed = whatsapp.parse_command("stage abcdef123456")
        self.assertEqual(parsed["cmd"], "stage")

    def test_memory_and_logs_read_only(self):
        reply = self.control.handle(event("memory plants", msg_id="a"))
        self.assertIn("note about plants", reply["text"])
        self.assertIn("untrusted", reply["text"])
        # Read-only: nothing written, nothing proposed/signed.
        self.assertEqual(self.transport.proposals(), [])
        self.assertFalse((self.root / "memory").exists())
        reply = self.control.handle(event("logs", msg_id="b"))
        self.assertIn("loop tick ok", reply["text"])

    def test_draft_stages_proposal_never_signs(self):
        reply = self.control.handle(
            event("draft post about the node", msg_id="c"))
        self.assertIn("staged", reply["text"])
        self.assertIn("sign on desktop", reply["text"])
        proposals = self.transport.proposals()
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0]["payload"]["draft"],
                         "post about the node")
        self.assertEqual(self.transport.decisions(), [])

    def test_stage_and_approve_protected_stay_unsigned(self):
        envelope = envelope_mod.make_envelope(
            self.identity, "publish", {"target": "x"})
        self.transport.put_proposal(envelope)
        short = envelope["envelope_hash"][:16]
        reply = self.control.handle(event(f"stage {short}", msg_id="d"))
        self.assertIn("staged", reply["text"])
        self.assertIn("nothing was signed", reply["text"].lower())
        reply = self.control.handle(
            event(f"approve {short}", msg_id="e"))
        self.assertIn("staged", reply["text"])
        self.assertIn("nothing was signed", reply["text"].lower())
        self.assertEqual(self.transport.decisions(), [])
        self.assertIn(envelope["envelope_hash"],
                      self.control.checkpoints)

    def test_stranger_refused_before_triage(self):
        self.assertIsNone(self.control.handle(
            event("memory plants", sender=STRANGER, msg_id="f")))
        self.assertIsNone(self.control.handle(
            event("draft hi", sender=STRANGER, msg_id="g")))
        self.assertEqual(self.transport.proposals(), [])


class DeepHealth(unittest.TestCase):
    def test_cuda_fixture_states(self):
        present = health_probes.cuda_probe(
            smi_text="NVIDIA GeForce RTX 3060 Laptop GPU, 1200, 6144")
        self.assertEqual(present["state"], "present")
        self.assertEqual(present["vram_total_mb"], 6144)
        absent = health_probes.cuda_probe(
            smi_text="No devices were found")
        self.assertEqual(absent["state"], "absent")
        missing = health_probes.cuda_probe(which=lambda _: None)
        self.assertEqual(missing["state"], "unknown")
        garbled = health_probes.cuda_probe(smi_text="???")
        self.assertEqual(garbled["state"], "unknown")

    def test_tunnel_half_open(self):
        up = health_probes.tunnel_probe(
            listener_up=True, last_handshake_at=990, now=1000)
        self.assertEqual(up["state"], "up")
        half = health_probes.tunnel_probe(
            listener_up=True, last_handshake_at=100, now=1000)
        self.assertEqual(half["state"], "half-open")
        down = health_probes.tunnel_probe(listener_up=False, now=1000)
        self.assertEqual(down["state"], "down")
        unknown = health_probes.tunnel_probe(now=1000)
        self.assertEqual(unknown["state"], "unknown")

    def test_whatsapp_awaiting_scan_never_paired(self):
        probe = health_probes.whatsapp_probe(
            {"state": "awaiting_scan", "qr": "payload"})
        self.assertEqual(probe["state"], "awaiting-scan")
        paired = health_probes.whatsapp_probe(
            {"state": "paired", "paired_masked": "+1 ••• 0142"})
        self.assertEqual(paired["state"], "paired")
        self.assertEqual(health_probes.whatsapp_probe(
            {"state": "disconnected"})["state"], "disconnected")
        self.assertEqual(health_probes.whatsapp_probe(
            None)["state"], "unknown")

    def test_sleep_gap(self):
        gap = health_probes.sleep_probe(
            last_beat_ts=0, now=7200, interval=1800)
        self.assertEqual(gap["state"], "gap-detected")
        clean = health_probes.sleep_probe(
            last_beat_ts=7000, now=7200, interval=1800)
        self.assertEqual(clean["state"], "clean")
        self.assertEqual(health_probes.sleep_probe(
            now=7200)["state"], "unknown")

    def test_heartbeat_carries_probes_and_attention(self):
        health = health_probes.deep_health(
            cuda=health_probes.cuda_probe(
                smi_text="No devices were found"),
            tunnel=health_probes.tunnel_probe(
                listener_up=True, last_handshake_at=0, now=10000),
            whatsapp=health_probes.whatsapp_probe(
                {"state": "awaiting_scan"}),
            sleep=health_probes.sleep_probe(
                last_beat_ts=0, now=7200, interval=1800))
        record = heartbeat.beat(now=10000, disk_free_gb=50,
                                probes=health)
        self.assertEqual(record["probes"]["cuda"]["state"], "absent")
        self.assertEqual(record["status"], "attention")
        joined = " ".join(record["attention"])
        self.assertIn("cuda: absent", joined)
        self.assertIn("tunnel: half-open", joined)
        self.assertIn("sleep: gap-detected", joined)
        # Awaiting scan is honest state, not an alarm by itself.
        self.assertNotIn("whatsapp:", joined)


if __name__ == "__main__":
    unittest.main()
