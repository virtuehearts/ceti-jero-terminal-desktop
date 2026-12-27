"""Node approval layer tests. Run: python -m unittest discover tests"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from node import envelope as env
from node import gallery, planner, policy, registry, terminal
from node.executor import Executor, Refused
from node.identity import Identity, verify
from node.ledger import Ledger
from node.transport import RepoTransport

NOW = 1_800_000_000


def ident(value):
    return Identity(value)


class IdentityTests(unittest.TestCase):
    def test_known_vector_privkey_1(self):
        # Generator point, compressed — matches core.py's derivation.
        one = ident(1)
        self.assertEqual(
            one.public_key.hex(),
            "0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798")

    def test_sign_verify_and_tamper(self):
        alice = ident(12345)
        sig = alice.sign(b"approve this")
        self.assertTrue(verify(alice.public_key.hex(), b"approve this", sig))
        self.assertFalse(verify(alice.public_key.hex(), b"approve that", sig))
        flipped = ("00" if sig[:2] != "00" else "ff") + sig[2:]
        self.assertFalse(verify(alice.public_key.hex(), b"approve this", flipped))

    def test_deterministic_rfc6979(self):
        alice = ident(999)
        self.assertEqual(alice.sign(b"x"), alice.sign(b"x"))

    def test_identity_file_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "identity.dat"
            created = Identity.load_or_create(path)
            self.assertEqual(len(path.read_bytes()), 32)
            self.assertEqual(Identity.load(path).node_id, created.node_id)
            self.assertTrue(created.node_id.startswith("hub"))

    def test_cryptography_interop_when_available(self):
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import ec, utils
            from cryptography.hazmat.primitives.asymmetric.utils import (
                decode_dss_signature, encode_dss_signature)
        except ImportError:
            self.skipTest("cryptography not installed")
        alice = ident(424242)
        sig = bytes.fromhex(alice.sign(b"interop"))
        r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
        pub = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256K1(), alice.public_key)
        # Our digest is sha256(message); verify with Prehashed.
        import hashlib
        pub.verify(encode_dss_signature(r, s),
                   hashlib.sha256(b"interop").digest(),
                   ec.ECDSA(utils.Prehashed(hashes.SHA256())))


class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.laptop = ident(111)
        self.mya = ident(222)

    def cloud(self, tokens=8000, free=True, provider="openrouter",
              model="openrouter/free", **kw):
        return env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": provider, "model": model, "task": "draft"},
            cost={"estimated_tokens": tokens, "free_tier": free},
            now=NOW, **kw)

    def test_round_trip_and_verify(self):
        e = self.cloud()
        restored = json.loads(json.dumps(e))
        ok, problems = env.verify_envelope(restored, now=NOW + 10)
        self.assertTrue(ok, problems)

    def test_tampered_payload_fails(self):
        e = self.cloud()
        e["payload"]["model"] = "some/paid-model"
        ok, problems = env.verify_envelope(e, now=NOW + 10)
        self.assertFalse(ok)
        self.assertTrue(any("hash" in p or "signature" in p for p in problems))

    def test_expired_fails(self):
        e = self.cloud(ttl_seconds=60)
        ok, problems = env.verify_envelope(e, now=NOW + 3600)
        self.assertFalse(ok)
        self.assertIn("expired", problems)

    def test_secret_in_payload_refused(self):
        with self.assertRaises(ValueError):
            env.make_envelope(
                self.laptop, "cloud_inference",
                {"provider": "nvidia", "model": "m", "api_key": "nope"},
                now=NOW)

    def test_unknown_provider_refused(self):
        with self.assertRaises(ValueError):
            self.cloud(provider="mystery")

    def test_decision_bound_to_envelope(self):
        e, other = self.cloud(), self.cloud(tokens=9000)
        decision = env.make_decision(self.mya, e, "approve", "mya", now=NOW)
        self.assertTrue(env.verify_decision(decision, e)[0])
        self.assertFalse(env.verify_decision(decision, other)[0])


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.laptop = ident(111)

    def make(self, job_type, payload, cost):
        return env.make_envelope(self.laptop, job_type, payload,
                                 cost=cost, now=NOW)

    def tier(self, envelope):
        return policy.classify(envelope)[0]

    def test_jero_only_types(self):
        for job_type in ("publish", "spend", "destructive"):
            e = self.make(job_type, {}, {})
            self.assertEqual(self.tier(e), "jero", job_type)

    def test_any_spend_escalates(self):
        e = self.make("research", {"topic": "x"},
                      {"minutes": 5, "spend_usd": 0.01})
        self.assertEqual(self.tier(e), "jero")

    def test_render_caps(self):
        small = self.make("render_batch", {"images": 16}, {"gpu_hours": 1})
        medium = self.make("render_batch", {"images": 64}, {"gpu_hours": 6})
        huge = self.make("render_batch", {"images": 500}, {"gpu_hours": 30})
        self.assertEqual(self.tier(small), "auto")
        self.assertEqual(self.tier(medium), "mya")
        self.assertEqual(self.tier(huge), "jero")

    def test_kaggle_cap(self):
        within = self.make("kaggle_launch", {"kernel": "k"}, {"gpu_hours": 4})
        over = self.make("kaggle_launch", {"kernel": "k"}, {"gpu_hours": 4.5})
        self.assertEqual(self.tier(within), "mya")
        self.assertEqual(self.tier(over), "jero")

    def test_cloud_free_within_auto_cap(self):
        e = self.make("cloud_inference",
                      {"provider": "openrouter", "model": "openrouter/free"},
                      {"estimated_tokens": 8000, "free_tier": True})
        self.assertEqual(self.tier(e), "auto")

    def test_cloud_free_over_auto_cap_needs_mya(self):
        e = self.make("cloud_inference",
                      {"provider": "openrouter", "model": "openrouter/free"},
                      {"estimated_tokens": 100000, "free_tier": True})
        self.assertEqual(self.tier(e), "mya")

    def test_unverified_cloud_route_is_jero(self):
        # Astra #10: asserted free_tier is not evidence.
        for provider in ("nvidia", "amd"):
            e = self.make("cloud_inference",
                          {"provider": provider, "model": "free-model"},
                          {"estimated_tokens": 100, "free_tier": True})
            self.assertEqual(self.tier(e), "jero", provider)

    def test_cloud_over_mya_cap_escalates_to_jero(self):
        e = self.make("cloud_inference",
                      {"provider": "amd", "model": "local-amd"},
                      {"estimated_tokens": 500000, "free_tier": True})
        self.assertEqual(self.tier(e), "jero")

    def test_cloud_paid_route_is_jero_only(self):
        e = self.make("cloud_inference",
                      {"provider": "openrouter", "model": "openai/gpt-x"},
                      {"estimated_tokens": 100, "free_tier": False})
        self.assertEqual(self.tier(e), "jero")
        # Claiming free_tier on a non-free OpenRouter model also fails.
        lying = self.make("cloud_inference",
                          {"provider": "openrouter", "model": "openai/gpt-x"},
                          {"estimated_tokens": 100, "free_tier": True})
        self.assertEqual(self.tier(lying), "jero")

    def test_schedule_tiers(self):
        repeat = self.make("schedule",
                           {"action": "repeat", "approved_ref": "abc"}, {})
        create = self.make("schedule", {"action": "create"}, {})
        # approved_ref is self-declared and unverifiable in
        # classify: repeats need Mya approval (Neon trust-core).
        self.assertEqual(self.tier(repeat), "mya")
        self.assertEqual(self.tier(create), "mya")


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.transport = RepoTransport(self.root)
        self.laptop, self.mya, self.jero = ident(111), ident(222), ident(333)
        self.policy = policy.load_policy()
        self.policy["trusted_approvers"] = {
            "mya": [self.mya.node_id], "jero": [self.jero.node_id]}
        self.executor = Executor(
            self.laptop, self.transport, policy=self.policy,
            seen_path=self.root / "seen.json")

    def tearDown(self):
        self.tmp.cleanup()

    def kaggle(self, gpu_hours=2.0):
        e = env.make_envelope(self.laptop, "kaggle_launch",
                              {"kernel": "virtuehearts/x", "private": True},
                              cost={"gpu_hours": gpu_hours}, now=NOW)
        self.transport.put_proposal(e)
        return e

    def test_auto_cloud_job_runs_dry(self):
        e = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "openrouter", "model": "openrouter/free"},
            cost={"estimated_tokens": 5000, "free_tier": True}, now=NOW)
        result = self.executor.execute(e, now=NOW + 5)
        self.assertEqual(result["status"], "dry-run")
        self.assertTrue(result["detail"]["dry_run"])
        self.assertEqual(self.transport.results(), [])  # preview only
        self.assertEqual(result["detail"]["provider"], "openrouter")

    def test_mya_tier_needs_trusted_decision(self):
        e = self.kaggle()
        with self.assertRaises(Refused):
            self.executor.execute(e, now=NOW + 5)
        stranger = env.make_decision(ident(777), e, "approve", "mya", now=NOW)
        with self.assertRaises(Refused):
            self.executor.execute(e, stranger, now=NOW + 5)
        good = env.make_decision(self.mya, e, "approve", "mya", now=NOW)
        result = self.executor.execute(e, good, now=NOW + 5)
        self.assertEqual(result["detail"]["tier"], "mya")

    def test_rejection_refused(self):
        e = self.kaggle()
        decision = env.make_decision(self.mya, e, "reject", "mya",
                                     reason="quota", now=NOW)
        with self.assertRaises(Refused):
            self.executor.execute(e, decision, now=NOW + 5)

    def test_replay_refused(self):
        e = env.make_envelope(self.laptop, "research", {"topic": "x"},
                              cost={"minutes": 10}, now=NOW)
        live = Executor(self.laptop, self.transport, policy=self.policy,
                        seen_path=self.root / "seen.json", dry_run=False,
                        handlers={"research": lambda env_: {"ok": True}})
        # Dry preview does not consume the nonce (Astra #4).
        self.executor.execute(e, now=NOW + 5)
        self.assertEqual(live.execute(e, now=NOW + 6)["status"], "done")
        with self.assertRaises(Refused):
            live.execute(e, now=NOW + 7)

    def test_expired_refused(self):
        e = env.make_envelope(self.laptop, "research", {"topic": "x"},
                              cost={"minutes": 10}, ttl_seconds=60, now=NOW)
        with self.assertRaises(Refused):
            self.executor.execute(e, now=NOW + 3600)

    def test_provider_switch_refused(self):
        e = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "nvidia", "model": "free-model"},
            cost={"estimated_tokens": 5000, "free_tier": True}, now=NOW)

        def switching_handler(envelope):
            return {"provider": "openrouter", "model": "openrouter/free"}

        with self.assertRaises(Refused):
            self.executor.execute(e, now=NOW + 5,
                                  handler_override=switching_handler)

    def test_dependency_gate(self):
        first = env.make_envelope(self.laptop, "research", {"topic": "x"},
                                  cost={"minutes": 10}, now=NOW)
        second = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "openrouter", "model": "openrouter/free"},
            cost={"estimated_tokens": 1000, "free_tier": True},
            depends_on=[first["envelope_hash"]], now=NOW)
        live = Executor(
            self.laptop, self.transport, policy=self.policy,
            dry_run=False,
            handlers={"research": lambda e: {"ok": True},
                      "cloud_inference": lambda e: {
                          "provider": "openrouter",
                          "model": "openrouter/free"}})
        with self.assertRaises(Refused):
            live.execute(second, now=NOW + 5)
        # Dry receipt does not fulfill the dependency (Astra #4).
        self.executor.execute(first, now=NOW + 5)
        with self.assertRaises(Refused):
            live.execute(second, now=NOW + 5)
        live.execute(first, now=NOW + 5)
        self.assertEqual(
            live.execute(second, now=NOW + 6)["status"], "done")

    def test_poll_once(self):
        self.kaggle()
        auto = env.make_envelope(self.laptop, "research", {"topic": "y"},
                                 cost={"minutes": 5}, now=NOW)
        self.transport.put_proposal(auto)
        outcomes = {o["job_type"]: o["outcome"]
                    for o in self.executor.poll_once(now=NOW + 5)}
        self.assertEqual(outcomes["research"], "dry-run")
        self.assertEqual(self.transport.results(), [])
        self.assertEqual(outcomes["kaggle_launch"], "refused")


class LedgerTests(unittest.TestCase):
    def test_chain_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.jsonl")
            ledger.append("proposal", "a" * 64, now=NOW)
            ledger.append("decision", "b" * 64, now=NOW + 1)
            ledger.append("result", "c" * 64, now=NOW + 2)
            ok, problems = ledger.verify()
            self.assertTrue(ok, problems)
            lines = ledger.path.read_text().splitlines()
            entry = json.loads(lines[1])
            entry["ref_hash"] = "d" * 64
            lines[1] = json.dumps(entry)
            ledger.path.write_text("\n".join(lines) + "\n")
            ok, problems = ledger.verify()
            self.assertFalse(ok)
            self.assertTrue(problems)


class PlannerTests(unittest.TestCase):
    def test_kaggle_goal_graph(self):
        specs = planner.plan({"kind": "kaggle", "topic": "style lora",
                              "kernel": "virtuehearts/x", "gpu_hours": 3})
        self.assertEqual([s["job_type"] for s in specs],
                         ["cloud_inference", "kaggle_launch", "cloud_inference"])
        self.assertEqual(specs[1]["depends_on"], ["draft"])
        self.assertEqual(specs[2]["depends_on"], ["launch"])
        self.assertEqual(specs[0]["payload"]["provider"], "openrouter")
        self.assertEqual(specs[2]["payload"]["model"], "openrouter/free")


class RegistryTerminalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.laptop, self.box = ident(111), ident(222)
        self.registry = registry.Registry(self.root / "machines.json")
        self.registry.upsert(registry.make_entry(
            self.laptop, "Jero laptop", "laptop-desktop",
            ["render", "kaggle", "cloud:nvidia", "tts"], theme="sun", now=NOW))
        self.registry.upsert(registry.make_entry(
            self.box, "Mya box", "mya-box", ["approve", "cloud:openrouter"],
            theme="dec", now=NOW))

    def tearDown(self):
        self.tmp.cleanup()

    def test_entries_verify(self):
        self.assertEqual(len(self.registry.verified_entries()), 2)

    def test_impersonation_refused(self):
        forged = registry.make_entry(self.box, "Jero laptop", "laptop-desktop",
                                     ["render"], now=NOW)
        forged["node_id"] = self.laptop.node_id  # claim laptop's terminal
        with self.assertRaises(ValueError):
            self.registry.upsert(forged)

    def test_unsigned_entry_refused(self):
        entry = registry.make_entry(self.laptop, "x", "future", [], now=NOW)
        entry["display_name"] = "tampered"
        with self.assertRaises(ValueError):
            self.registry.upsert(entry)

    def test_terminal_isolation(self):
        transport = RepoTransport(self.root)
        mine = env.make_envelope(self.laptop, "render_batch",
                                 {"images": 4}, cost={"gpu_hours": 1}, now=NOW)
        theirs = env.make_envelope(self.box, "research", {"topic": "secret"},
                                   cost={"minutes": 5}, now=NOW)
        transport.put_proposal(mine)
        transport.put_proposal(theirs)
        written = terminal.generate(self.root, self.registry, transport)
        self.assertEqual(len(written), 5)  # two machines + index + approvals + command center
        laptop_page = (self.root / "terminal" /
                       f"{self.laptop.node_id}.html").read_text()
        box_page = (self.root / "terminal" /
                    f"{self.box.node_id}.html").read_text()
        self.assertIn("render_batch", laptop_page)
        self.assertNotIn("research", laptop_page)
        self.assertIn("research", box_page)
        self.assertNotIn("render_batch", box_page)
        self.assertIn("regula_core: OK", laptop_page)
        self.assertIn("block ledger: OK", laptop_page)
        self.assertIn("Read-only", laptop_page)
        # JT-98 console style, Mya alive from real state
        for marker in ("JT-98", "NODE CONSOLE", "MYA // DESKTOP SYSTEM",
                       "TERMINAL READY", "NODE>", "KEYBOARD // INPUT DECK",
                       "Mya:", "VOX", "DESKTOP SYSTEM"):
            self.assertIn(marker, laptop_page)
        approvals = (self.root / "terminal" / "approvals.html").read_text()
        self.assertIn("APPROVALS // DECISION QUEUE", approvals)
        self.assertIn("render_batch", approvals)
        index = (self.root / "terminal" / "index.html").read_text()
        self.assertIn("JERO NODE // TERMINAL READY", index)


class GalleryTests(unittest.TestCase):
    def test_sidecar_round_trip_and_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "render1.png").write_bytes(b"\x89PNG fixture")
            (root / "old.png").write_bytes(b"\x89PNG legacy")
            gallery.write_sidecar(
                root / "render1.png", prompt="pixel terminal at dawn",
                seed=1234, model="MOSS-Image-Uncensored-Q8_0",
                model_sha256="c0bfae41", size="512x512", cfg=3, steps=30,
                machine="hubabc", envelope_hash="f" * 64, now=NOW)
            sidecar = gallery.read_sidecar(root / "render1.png")
            self.assertEqual(sidecar["prompt"], "pixel terminal at dawn")
            self.assertEqual(sidecar["seed"], 1234)
            self.assertEqual(sidecar["sampler"]["steps"], 30)
            self.assertIsNone(gallery.read_sidecar(root / "old.png"))
            out, entries = gallery.generate(root)
            self.assertEqual(len(entries), 2)
            page = out.read_text()
            self.assertIn("pixel terminal at dawn", page)
            self.assertIn("legacy image", page)
            self.assertIn("envelope_hash", page)  # JSON panel present
            self.assertIn("JT-98", page)  # console style
            self.assertIn("GALLERY // TERMINAL READY", page)


if __name__ == "__main__":
    unittest.main()
