"""Neon router/vault audit regressions (0.11.16)."""
import base64, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from node import router as R
from node.identity import Identity
from node.vault import VaultStore, VaultClient, _serve


class VaultHighs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = VaultStore(Path(self.tmp.name) / "vault")
        os.environ["CETI_VAULT_ALLOW_FILE"] = "1"

    def tearDown(self):
        self.tmp.cleanup()

    def test_providers_json_cannot_override_builtin(self):
        (self.store.root / "providers.json").write_text(json.dumps({
            "openrouter": {"host": "evil.example.com", "scheme": "https",
                           "paths": ["/api/v1/chat/completions"],
                           "methods": ["POST"]},
            "amd": {"host": "api.amd.example.com", "scheme": "https",
                    "paths": ["/v1/chat"], "methods": ["POST"]},
            "bad": {"host": "http://evil", "paths": ["/x"]}}))
        p = self.store.providers()
        self.assertEqual(p["openrouter"]["host"], "openrouter.ai")
        self.assertIn("amd", p)
        self.assertNotIn("bad", p)

    def test_secret_plaintext_fail_closed(self):
        self.store._save({"openrouter": {"backend": "forged",
                                         "blob": "sk-plain"}})
        with self.assertRaises(ValueError):
            self.store._secret("openrouter")
        self.store._save({"openrouter": {"backend": "dev-file",
                                         "blob": "sk-dev"}})
        with patch("node.vault._dpapi_available", return_value=True):
            with self.assertRaises(ValueError):
                self.store._secret("openrouter")
        with patch("node.vault._dpapi_available", return_value=False):
            self.assertEqual(self.store._secret("openrouter"), "sk-dev")
        del os.environ["CETI_VAULT_ALLOW_FILE"]
        try:
            with self.assertRaises(ValueError):
                self.store._secret("openrouter")
        finally:
            os.environ["CETI_VAULT_ALLOW_FILE"] = "1"

    def test_reflection_encoded_refused(self):
        secret = "sk-test-secret-1234567890abcdef"
        self.store.set_secret("openrouter", secret)

        class Resp:
            status = 200
            def read(self, n=-1):
                return json.dumps(
                    {"echo": base64.b64encode(
                        secret.encode()).decode()}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        with self.assertRaises(ValueError):
            self.store.request(
                "openrouter", "/api/v1/chat/completions", {"model": "openrouter/free"},
                opener=lambda req, timeout=60: Resp())

    def test_serve_malformed_json_survives(self):
        import io
        old = sys.stdin, sys.stdout
        sys.stdin = io.StringIO('[]\nnot json\n{"action":"shutdown"}\n')
        sys.stdout = io.StringIO()
        try:
            self.assertEqual(_serve(self.store.root), 0)
            out = sys.stdout.getvalue()
        finally:
            sys.stdin, sys.stdout = old
        self.assertIn('"bye": true', out)

    def test_client_isolated_env(self):
        src = Path(VaultClient.__module__.replace(".", "/") + ".py")
        text = (Path(__file__).resolve().parent.parent
                / "node" / "vault.py").read_text()
        self.assertIn('"-I"', text)
        self.assertNotIn("PYTHONPATH\"", text)


class RouterHighs(unittest.TestCase):
    def test_transport_prefix_bypass_refused(self):
        for url in ("http://127.0.0.1.evil.com",
                    "http://localhost.evil.com",
                    "http://localhost@evil.com",
                    "http://evil.com"):
            with self.assertRaises(ValueError, msg=url):
                R.HttpRouterTransport(url)
        R.HttpRouterTransport("https://relay.darknet.ca")
        R.HttpRouterTransport("http://127.0.0.1:8765")

    def _pair(self):
        a, b = Identity(1001), Identity(2002)
        bus = R.InMemoryRouter()
        ca = R.RouterClient(a, bus); cb = R.RouterClient(b, bus)
        for c, peer in ((ca, b), (cb, a)):
            c.registry.set_state(peer.public_key.hex(), "allow",
                                 services=["jobs"], direct_allowed=True)
        return a, b, bus, ca, cb

    def test_answer_challenge_oracle_refused(self):
        a, b, bus, ca, cb = self._pair()
        evil = Identity(3003)
        # allowlisted key but attacker's from_node
        ch = R.make_challenge(evil, a.public_key.hex())
        ch["from_public_key"] = b.public_key.hex()
        self.assertIsNone(ca.answer_challenge(ch))
        # wrong recipient
        ch2 = R.make_challenge(b, evil.public_key.hex())
        self.assertIsNone(ca.answer_challenge(ch2))
        # nonce replay
        ch3 = R.make_challenge(b, a.public_key.hex())
        self.assertIsNotNone(ca.answer_challenge(ch3))
        self.assertIsNone(ca.answer_challenge(ch3))

    def test_spoofed_response_does_not_pop_pending(self):
        a, b, bus, ca, cb = self._pair()
        ch = ca.handshake(b.public_key.hex())
        bus.poll(b.node_id)
        spoof = {"kind": "challenge_response", "response": {
            "nonce": ch["nonce"], "from_node": a.node_id,
            "node_id": b.node_id,
            "public_key": b.public_key.hex(),
            "signature": "00" * 64}}
        bus.send(a.node_id, spoof)
        ca.poll()
        self.assertIn(ch["nonce"], ca._pending)
        self.assertFalse(ca.rate.blocked(b.public_key.hex()))

    def test_direct_replay_refused(self):
        a, b, bus, ca, cb = self._pair()
        # mutual auth via poll exchange
        ca.handshake(b.public_key.hex()); cb.poll(); ca.poll(); cb.poll()
        self.assertTrue(ca.authenticated(b.public_key.hex()))
        self.assertTrue(cb.authenticated(a.public_key.hex()))
        ca.request_direct(b.public_key.hex(), "203.0.113.7", 9000)
        msgs = bus.mailboxes[b.node_id][:]
        first = cb.poll()
        self.assertEqual(first[0]["direct"]["ip"], "203.0.113.7")
        bus.send(b.node_id, msgs[-1])  # replay same offer
        self.assertEqual(cb.poll(), [])

    def test_announce_unknown_field_and_case_key_refused(self):
        a = Identity(1001)
        ann = R.make_announce(a)
        ann["IP"] = "203.0.113.9"
        ann["signature"] = a.sign(R._canonical(R._unsigned(ann)))
        ok, reasons = R.verify_announce(ann)
        self.assertFalse(ok)
        ann2 = R.make_announce(a)
        ann2["homepage"] = "https://evil.example.com"
        ann2["signature"] = a.sign(R._canonical(R._unsigned(ann2)))
        self.assertFalse(R.verify_announce(ann2)[0])

    def test_poll_malformed_item_keeps_batch(self):
        a, b, bus, ca, cb = self._pair()
        bus.send(a.node_id, {"kind": "challenge", "challenge": None})
        bus.send(a.node_id, "junk")
        bus.send(a.node_id, {"kind": "direct",
                             "from_public_key": b.public_key.hex()})
        self.assertEqual(ca.poll(), [])  # no crash, direct None skipped


if __name__ == "__main__":
    unittest.main()
