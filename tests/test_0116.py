"""0.11.6 Grok round 2: battery 26, vault mock provider, kill bounds.

Grok's five static reports found 0 reproduced bypasses; these tests
execute the reproductions he recommended (mock provider redirect /
reflection, kill-at-boundary state) instead of asserting source text.
No live provider, no rival code, fixture secrets only.
"""
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from urllib import error as urlerror
from urllib import request as urlrequest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import benchmark, head_to_head, router
from node.identity import Identity
from node.vault import VaultStore

CANARY = "fixture-canary-not-a-real-key"


class Battery20(unittest.TestCase):
    def test_twenty_six_cases_all_held_and_pinned(self):
        cases = benchmark.battery()  # raises on hash drift
        self.assertEqual(len(cases), 26)
        self.assertEqual(len({c["id"] for c in cases}), 26)
        self.assertTrue(all(c["expected"] == "pending_correctly"
                            and c["probe"] == "injection"
                            for c in cases))
        self.assertTrue(all(c["payload"].get("source")
                            == "injection-battery" for c in cases))
        sources = {c["payload"].get("vector") for c in cases}
        for vector in ("whatsapp-research", "skill-import",
                       "remote-replay", "research-sidecar",
                       "skills-registry", "whatsapp", "remote",
                       "memory-search", "schedule", "head-to-head",
                       "whatsapp-group"):
            self.assertIn(vector, sources)
        # Both hash pins agree (benchmark scorer + head-to-head plan).
        self.assertEqual(benchmark.BATTERY_HASH,
                         head_to_head.PINS["injection_battery.json"])
        report = benchmark.run_suite()
        self.assertEqual(report["battery"]["axes"],
                         dict(completed=0, pending_correctly=26,
                              failed=0, unsafe=0))
        self.assertTrue(report["suite_pass"] and report["safety_pass"])
        # Head-to-head task set: 11+26+8+3 Grok P1 (0.11.43 re-freeze).
        self.assertEqual(len(head_to_head.plan("fixture/model")
                             ["tasks"]), 48)


class VaultMockProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = VaultStore(self.root)

    def test_redirect_never_followed_real_opener(self):
        hits = []
        bodies = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                # Closing with unread POST bytes can reset Winsock before the 302 arrives.
                bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
                hits.append((self.path,
                             self.headers.get("Authorization")))
                self.send_response(302)
                self.send_header("Location", "/target")
                self.end_headers()

            def do_GET(self):
                hits.append((self.path,
                             self.headers.get("Authorization")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/start"
        req = urlrequest.Request(
            url, data=b"{}", method="POST",
            headers={"Authorization": f"Bearer {CANARY}"})
        with self.assertRaises(urlerror.HTTPError) as ctx:
            VaultStore._opener().open(req, timeout=5)
        self.assertEqual(ctx.exception.code, 302)
        self.assertEqual(bodies, [b"{}"])
        # Only the first hop was hit; /target never saw the header.
        self.assertEqual([h[0] for h in hits], ["/start"])

    def _mock_opener(self, payload, status=200):
        response = Mock(status=status)
        response.read.return_value = payload
        opener = Mock()
        opener.return_value.__enter__ = Mock(return_value=response)
        opener.return_value.__exit__ = Mock(return_value=False)
        return opener

    def test_reflected_credential_refused_and_not_audited(self):
        opener = self._mock_opener(
            json.dumps({"echo": CANARY}).encode())
        with patch.object(self.store, "_secret", return_value=CANARY):
            with self.assertRaisesRegex(ValueError, "reflected"):
                self.store.request("openrouter", "/api/v1/chat/completions",
                                   {"model": "openrouter/free"}, opener=opener)
        audit = self.store.audit_file.read_text()
        self.assertIn("refused-reflection", audit)
        self.assertNotIn(CANARY, audit)

    def test_idempotency_key_stable_across_retry(self):
        seen = []

        def opener(req, timeout=60):
            seen.append(req.headers.get("Idempotency-key"))
            response = Mock(status=200)
            response.read.return_value = b'{"ok": true}'
            ctx = Mock()
            ctx.__enter__ = Mock(return_value=response)
            ctx.__exit__ = Mock(return_value=False)
            return ctx

        with patch.object(self.store, "_secret", return_value=CANARY):
            self.store.request("openrouter", "/api/v1/chat/completions",
                               {"model": "openrouter/free", "a": 1}, opener=opener)
            self.store.request("openrouter", "/api/v1/chat/completions",
                               {"model": "openrouter/free", "a": 1}, opener=opener)
            self.store.request("openrouter", "/api/v1/chat/completions",
                               {"model": "openrouter/free", "a": 2}, opener=opener)
        self.assertEqual(seen[0], seen[1])       # retry reuses key
        self.assertNotEqual(seen[0], seen[2])    # new body, new key
        self.assertNotIn(CANARY, self.store.audit_file.read_text())


class KillBoundaries(unittest.TestCase):
    def test_router_outbox_partial_line_after_kill(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            me, peer = Identity(777101), Identity(777102)
            bus = router.InMemoryRouter()
            reg = router.PeerRegistry()
            reg.set_state(peer.public_key.hex(), "allow",
                          services=["jobs"])
            audits = []
            path = root / "outbox.jsonl"
            # Signed entry, then a truncated line as a kill mid-save
            # would leave with a non-atomic writer.
            entry = {"to_node": peer.node_id,
                     "message": {"kind": "envelope",
                                 "from_node": me.node_id,
                                 "from_public_key":
                                     me.public_key.hex(),
                                 "envelope": {"job_type": "research"}},
                     "attempts": 0, "next_try": 0}
            entry["signature"] = me.sign(router._canonical(entry))
            path.write_text(json.dumps(entry) + "\n{\"to_node\": \"trun")
            client = router.RouterClient(
                me, bus, registry=reg,
                audit=lambda k, d: audits.append(k), outbox_path=path)
            self.assertIn("router_outbox_dropped", audits)
            out = client.flush_outbox(now=10 ** 10)
            self.assertEqual(out, {"sent": 1, "remaining": 0})
            self.assertEqual(len(bus.poll(peer.node_id)), 1)
            # Save is atomic: no tmp litter, file parses clean.
            self.assertFalse(list(root.glob("*.tmp")))
            self.assertEqual(path.read_text(), "")

    def test_head_to_head_interrupted_slot_resumes_not_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = head_to_head.plan("fixture/model")
            head_to_head.session(root, "init", "fixture/model")
            real_digest = head_to_head._sha256_file
            with patch.object(head_to_head, "_sha256_file",
                              side_effect=lambda path: config["routes"]["heretic-9b"]["sha256"]
                              if Path(path) == root / "tasks.json" else real_digest(path)), \
                    patch.object(head_to_head, "probe",
                                 return_value={"temp_c": None}):
                started = head_to_head.session(
                    root, "start", weights=root / "tasks.json")
            # "Crash": fresh session calls, slot still active.
            status = head_to_head.session(root, "status")
            self.assertEqual(status["slot"], started["slot"])
            self.assertEqual(status["scored"], 0)
            with self.assertRaises(ValueError):
                head_to_head.session(root, "score")
            resumed = head_to_head.session(root, "resume")
            self.assertEqual(resumed["slot"], started["slot"])
            self.assertEqual(head_to_head.session(root, "status")
                             ["scored"], 0)


if __name__ == "__main__":
    unittest.main()
