"""0.9.8 remote workbench / Android lite / node-to-node tests.

End-to-end: two node identities (phone + laptop), signed proposal
phone->laptop, policy tiers, execution, signed result return,
rejection, crash-review parking, replay refusal.
"""

import json
import tempfile
import unittest
from pathlib import Path

from node import envelope as env_mod
from node import remote as remote_mod
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport

NOW = 1_800_000_000
ROOT = Path(__file__).resolve().parent.parent


class NodeToNodeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.phone = Identity(11111)
        self.laptop = Identity(22222)
        self.transport = RepoTransport(self.root)
        self.ledger = Ledger(self.root / "node-state" / "ledger.jsonl")
        self.dispatch = SignedDispatch(
            self.laptop, self.transport, ledger=self.ledger)
        self.remote = remote_mod.RemoteJobs(
            self.dispatch,
            allowlist=[self.phone.public_key.hex()])
        self.ran = []

    def tearDown(self):
        self.tmp.cleanup()

    def handler(self, envelope):
        self.ran.append(envelope["envelope_hash"])
        return {"name": "result.md", "chars": 42}

    def propose(self, job_type, payload, cost=None):
        return env_mod.make_envelope(
            self.phone, job_type, payload, cost=cost or {}, now=NOW)


class NodeToNodeTests(NodeToNodeCase):
    def test_auto_job_executes_signed_result_returns(self):
        envelope = self.propose(
            "research", {"topic": "plants", "minutes": 10},
            {"minutes": 10})
        out = self.remote.submit(envelope, handler=self.handler,
                                 now=NOW)
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["tier"], "auto")
        self.assertEqual(self.ran, [envelope["envelope_hash"]])
        results = self.transport.results()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "done")
        ok, _ = self.ledger.verify()
        self.assertTrue(ok)

    def test_protected_pending_owner_only_never_runs(self):
        envelope = self.propose("publish", {"channel": "x"})
        out = self.remote.submit(envelope, handler=self.handler,
                                 now=NOW)
        self.assertEqual(out["status"], "pending")
        self.assertEqual(out["tier"], "jero")
        self.assertEqual(self.ran, [])
        self.assertEqual(len(self.transport.proposals()), 1)

    def test_rejection_blocks_execution(self):
        envelope = self.propose(
            "research", {"topic": "x", "minutes": 5}, {"minutes": 5})
        # Trusted rejection: policy trusts laptop node as jero here.
        self.dispatch.policy = dict(
            self.dispatch.policy,
            trusted_approvers={"jero": [self.laptop.node_id],
                               "mya": []})
        decision = env_mod.make_decision(
            self.laptop, envelope, "reject", "jero",
            reason="not now", now=NOW)
        self.transport.put_decision(decision)
        out = self.remote.submit(envelope, handler=self.handler,
                                 now=NOW)
        self.assertEqual(out["status"], "review")
        self.assertEqual(self.ran, [])

    def test_replay_refused(self):
        envelope = self.propose(
            "research", {"topic": "x", "minutes": 5}, {"minutes": 5})
        self.remote.submit(envelope, handler=self.handler, now=NOW)
        with self.assertRaises(remote_mod.RemoteRefused):
            self.remote.submit(envelope, handler=self.handler, now=NOW)
        self.assertEqual(len(self.ran), 1)

    def test_allowlist_and_tamper_refused(self):
        stranger = Identity(33333)
        envelope = env_mod.make_envelope(
            stranger, "research", {"topic": "x", "minutes": 5},
            cost={"minutes": 5}, now=NOW)
        with self.assertRaises(remote_mod.RemoteRefused):
            self.remote.submit(envelope, handler=self.handler, now=NOW)
        good = self.propose(
            "research", {"topic": "x", "minutes": 5}, {"minutes": 5})
        good["payload"] = {"topic": "tampered", "minutes": 5}
        with self.assertRaises(remote_mod.RemoteRefused):
            self.remote.submit(good, handler=self.handler, now=NOW)

    def test_crash_parks_review_no_duplicate(self):
        envelope = self.propose(
            "research", {"topic": "x", "minutes": 5}, {"minutes": 5})

        def boom(env):
            self.ran.append(env["envelope_hash"])
            raise RuntimeError("simulated crash mid-handler")

        with self.assertRaises(RuntimeError):
            self.remote.submit(envelope, handler=boom, now=NOW)
        # Signed failed result exists; replay refused, no second run.
        with self.assertRaises(remote_mod.RemoteRefused):
            self.remote.submit(envelope, handler=self.handler, now=NOW)
        self.assertEqual(len(self.ran), 1)

    def test_cloud_route_explicit_no_switch(self):
        with self.assertRaises(ValueError):
            self.propose("cloud_inference", {"task": "hi"})
        envelope = self.propose(
            "cloud_inference",
            {"provider": "openrouter", "model": "openrouter/free",
             "task": "hi"},
            {"estimated_tokens": 1000, "free_tier": True})
        out = self.remote.submit(envelope, handler=self.handler,
                                 now=NOW)
        self.assertIn(out["status"], ("done", "pending", "queued"))


class AuthTests(unittest.TestCase):
    def test_pairing_code_session_expiry_attempts(self):
        auth = remote_mod.PairingAuth(clock=lambda: NOW)
        code = auth.new_pairing_code(now=NOW)
        with self.assertRaises(remote_mod.RemoteRefused):
            auth.pair("000000" if code != "000000" else "111111",
                      "phone", now=NOW)
        token = auth.pair(code, "phone", now=NOW)
        self.assertIsNotNone(auth.check_session(token, now=NOW))
        self.assertIsNone(auth.check_session(token, now=NOW + 90000))
        self.assertIsNone(auth.check_session("bogus", now=NOW))
        # Code is single-use.
        with self.assertRaises(remote_mod.RemoteRefused):
            auth.pair(code, "phone", now=NOW)

    def test_identity_challenge(self):
        auth = remote_mod.PairingAuth(clock=lambda: NOW)
        phone = Identity(44444)
        nonce = auth.challenge(now=NOW)
        sig = phone.sign(f"ceti-remote-challenge:{nonce}".encode())
        self.assertTrue(auth.verify_challenge(
            phone.public_key.hex(), nonce, sig, now=NOW))
        # Nonce single-use.
        self.assertFalse(auth.verify_challenge(
            phone.public_key.hex(), nonce, sig, now=NOW))

    def test_tunnel_command_no_secret_in_argv(self):
        argv, meta = remote_mod.tunnel_command("mya.example.ca")
        self.assertNotIn("token-value", " ".join(argv))
        self.assertIn("${CF_TUNNEL_TOKEN}", argv)
        with self.assertRaises(ValueError):
            remote_mod.tunnel_command("https://evil.example/x")


class PwaTests(unittest.TestCase):
    def test_manifest_and_shell(self):
        manifest = json.loads(
            (ROOT / "android" / "manifest.webmanifest").read_text())
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/android/")
        shell = (ROOT / "android" / "index.html").read_text()
        self.assertIn("ANDROID LITE", shell)
        self.assertIn("offline", shell.lower())
        self.assertIn("serviceWorker", shell)
        sw = (ROOT / "android" / "sw.js").read_text()
        self.assertIn("mya-lite", sw)

    def test_offline_queue_entry(self):
        entry = remote_mod.offline_queue_entry(
            "research", {"topic": "x"}, {"minutes": 5})
        self.assertEqual(entry["state"], "offline-queued")
        with self.assertRaises(ValueError):
            remote_mod.offline_queue_entry("qemu_worker", {})

    def test_branch_labels_in_docs(self):
        remote_doc = (ROOT / "REMOTE.md").read_text()
        self.assertIn("Desktop = full branch", remote_doc)
        self.assertIn("Android = lite branch", remote_doc)
        self.assertIn("not built/proven", remote_doc.lower()
                      .replace("not built or proven", "not built/proven")
                      if "not built or proven" in remote_doc.lower()
                      else remote_doc.lower())


if __name__ == "__main__":
    unittest.main()
