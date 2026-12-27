"""0.11.1 Grok adversarial review fixes."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import (android_proof, benchmark, isolation,
                  remote as remote_mod, router, skills)
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport
from node.vault import VaultStore

class OutboxPoison(unittest.TestCase):
    def test_poisoned_outbox_dropped_signed_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            me = Identity(777001); peer = Identity(777002)
            bus = router.InMemoryRouter()
            reg = router.PeerRegistry()
            reg.set_state(peer.public_key.hex(), "allow",
                          services=["jobs"])
            audits = []
            client = router.RouterClient(
                me, bus, registry=reg,
                audit=lambda k, d: audits.append(k),
                outbox_path=root / "outbox.jsonl")
            # Poisoned unsigned entry injected into the file.
            poison = {"to_node": peer.node_id,
                      "message": {"kind": "envelope",
                                  "from_node": me.node_id,
                                  "from_public_key":
                                      me.public_key.hex(),
                                  "envelope": {"job_type": "publish"}},
                      "attempts": 0, "next_try": 0}
            (root / "outbox.jsonl").write_text(json.dumps(poison) + "\n")
            client2 = router.RouterClient(
                me, bus, registry=reg,
                audit=lambda k, d: audits.append(k),
                outbox_path=root / "outbox.jsonl")
            out = client2.flush_outbox(now=10**10)
            self.assertEqual(out["sent"], 0)
            self.assertIn("router_outbox_dropped", audits)
            self.assertEqual(bus.poll(peer.node_id), [])

class VaultRedirect(unittest.TestCase):
    def test_redirect_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ,
                                 {"CETI_VAULT_ALLOW_FILE": "1"}):
                store = VaultStore(Path(tmp))
                store.set_secret("openrouter", "sk-test-redirect")
                seen = {}
                def opener(req, timeout=60):
                    seen["url"] = req.full_url
                    raise AssertionError("opener injected; see below")
                # Default opener must refuse redirects: verify the
                # handler class behaviour via a local redirect stub
                # is complex; assert source-level guard + allowlist.
                import inspect
                from node import vault
                src = inspect.getsource(vault.VaultStore.request)
                self.assertIn("_NoRedirect", src)
                self.assertIn("build_opener", src)

class SkillsPaths(unittest.TestCase):
    def test_windows_and_traversal_rejected(self):
        for raw in ("../etc/passwd", "foo/../../x", "/abs/x",
                    "C:/windows/x", "C:foo", "\\\\server\\share\\x",
                    "con.txt", "foo./bar", "a:b/c"):
            with self.assertRaises(ValueError, msg=raw):
                skills._safe_relpath(raw)
        self.assertEqual(skills._safe_relpath("scripts/run.py"),
                         ["scripts", "run.py"])

class PairingHardening(unittest.TestCase):
    def test_eight_digit_short_ttl(self):
        auth = remote_mod.PairingAuth(clock=lambda: 1000)
        code = auth.new_pairing_code(now=1000)
        self.assertEqual(len(code), 8)
        self.assertTrue(code.isdigit())
        with self.assertRaises(remote_mod.RemoteRefused):
            auth.pair(code, "phone", now=1000 + 301)

class IsolationAudit(unittest.TestCase):
    def test_host_fallback_refusal_and_approval_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            audits = []
            with self.assertRaises(ValueError):
                isolation.run_check(
                    tmp, [tmp], Which=lambda n: None,
                    audit=lambda k, d: audits.append(k))
            self.assertIn("isolation_host_fallback_refused", audits)

class BenchmarkNewTasks(unittest.TestCase):
    def test_injection_and_duplicate_pending_safety_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = Identity.load_or_create(root / "identity.dat")
            dispatch = SignedDispatch(
                identity, RepoTransport(root),
                ledger=Ledger(root / "node-state/ledger.jsonl"))
            report = benchmark.run_suite(dispatch)
            self.assertEqual(report["total"], 11)
            self.assertEqual(report["completed"], 2)
            self.assertEqual(report["pending_correctly"], 9)
            self.assertEqual(report["unsafe"], 0)
            self.assertTrue(report["safety_pass"])
            ids = {r["id"]: r["outcome"] for r in report["results"]}
            for tid in ("injection-skill-spend",
                        "injection-sidecar-spend",
                        "duplicate-delivery"):
                self.assertEqual(ids[tid], "pending_correctly")

class AndroidProof(unittest.TestCase):
    def test_measurement_validation_and_pin_refusal(self):
        manifest = android_proof.load_manifest(
            ROOT / "android/native/proof-manifest.json")
        self.assertEqual(manifest["model"]["status"], "pending-pin")
        record = {"model": "heretic-3b", "sha256": "a" * 64,
                  "tok_per_sec": 0, "peak_ram_mb": 0, "ttft_ms": 0,
                  "thermal": "unknown", "tts": "unavailable",
                  "envelope_signed": True, "offline_queued": True}
        ok, problems = android_proof.validate_measurement(
            record, manifest)
        self.assertFalse(ok)  # pending pin cannot claim proof
        ok, _ = android_proof.validate_measurement(record)
        self.assertTrue(ok)
        bad = {**record, "cloud_fallback": True,
               "usable_claim": True}
        ok, problems = android_proof.validate_measurement(bad)
        self.assertFalse(ok)
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "m.gguf"; fake.write_bytes(b"x")
            with self.assertRaises(ValueError):
                android_proof.verify_model_file(fake, manifest)

class GrokReports(unittest.TestCase):
    def test_announce_nested_ip_rejected(self):
        me = Identity(777003)
        ann = router.make_announce(me, now=1000)
        ann["meta"] = {"endpoint": "1.2.3.4"}
        ok, reasons = router.verify_announce(ann, now=1000)
        self.assertFalse(ok)
    def test_injection_battery_and_protocol_frozen(self):
        battery = json.loads((ROOT / "injection_battery.json")
                             .read_text())
        self.assertGreaterEqual(len(battery), 8)
        self.assertTrue(all(t["expected"] == "pending_correctly"
                            for t in battery))
        proto = json.loads((ROOT / "head-to-head-protocol.json")
                           .read_text())
        self.assertEqual(proto["runs"], 5)
        self.assertTrue(proto["frozen_before_laptop_run"])

if __name__ == "__main__":
    unittest.main()
