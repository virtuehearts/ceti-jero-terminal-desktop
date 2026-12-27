"""0.9.9 CETI router authenticated transport + quick-create tests.

Announce carries no IP, mutual auth before direct, relay job
phone->laptop->signed result, deny/mute drops, replay/tamper
refused, offline queue flush, payload encryption vs router.
"""

import json
import tempfile
import time
import unittest
from pathlib import Path

from node import create as create_mod
from node import envelope as env_mod
from node import router as router_mod
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.remote import RemoteJobs
from node.transport import RepoTransport

# Real clock: announce freshness (stale/future) is verified
# against wall time by the router contract (0.11.11).
NOW = int(time.time())


class RouterCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.phone = Identity(31337)
        self.laptop = Identity(42424)
        self.router = router_mod.InMemoryRouter()
        self.audit_log = []
        audit = lambda kind, detail: self.audit_log.append(kind)
        self.phone_reg = router_mod.PeerRegistry()
        self.laptop_reg = router_mod.PeerRegistry()
        self.phone_client = router_mod.RouterClient(
            self.phone, self.router, registry=self.phone_reg,
            audit=audit, branch="android-lite",
            capabilities=("chat", "tts"), clock=lambda: NOW,
            outbox_path=self.root / "phone-outbox.jsonl")
        self.laptop_client = router_mod.RouterClient(
            self.laptop, self.router, registry=self.laptop_reg,
            audit=audit, branch="desktop",
            capabilities=("jobs", "image", "tts", "chat"),
            clock=lambda: NOW)
        # Jero allowlists both directions with service permissions.
        self.laptop_reg.set_state(
            self.phone.public_key.hex(), "allow", services=["jobs"])
        self.phone_reg.set_state(
            self.laptop.public_key.hex(), "allow",
            services=["jobs", "chat"])

    def tearDown(self):
        self.tmp.cleanup()

    def mutual_auth(self):
        challenge = self.phone_client.handshake(
            self.laptop.public_key.hex())
        self.laptop_client.poll()   # answers + challenges back
        self.phone_client.poll()    # completes + answers back
        self.laptop_client.poll()   # completes
        return challenge


class AnnounceAuthTests(RouterCase):
    def test_announce_carries_no_ip(self):
        announce = self.phone_client.announce()
        for key in ("ip", "host", "hostname", "address", "url",
                    "port", "endpoint"):
            self.assertNotIn(key, announce)
        ok, reasons = router_mod.verify_announce(announce, now=NOW)
        self.assertTrue(ok, reasons)
        # Forged announce with an IP is refused by the router.
        forged = dict(announce, ip="203.0.113.7")
        ok, reasons = router_mod.verify_announce(forged, now=NOW)
        self.assertFalse(ok)
        with self.assertRaises(router_mod.RouterRefused):
            self.router.announce(forged)

    def test_discovery_records_peers_fail_closed(self):
        self.phone_client.announce()
        self.laptop_client.announce()
        found = self.laptop_client.discover()
        self.assertEqual([p["node_id"] for p in found],
                         [self.phone.node_id])
        stranger = Identity(999)
        self.assertEqual(
            self.laptop_reg.state_of(stranger.public_key.hex()),
            "deny")

    def test_mutual_auth_before_direct(self):
        # Direct before auth: refused, no IP sent.
        self.laptop_reg.set_state(
            self.phone.public_key.hex(), "allow", services=["jobs"],
            direct_allowed=True)
        self.phone_reg.set_state(
            self.laptop.public_key.hex(), "allow", services=["jobs"],
            direct_allowed=True)
        with self.assertRaises(router_mod.RouterRefused):
            self.phone_client.request_direct(
                self.laptop.public_key.hex(), "192.168.1.50", 8765)
        self.assertEqual(self.router.mailboxes, {})
        # Mutual auth over relay, then direct offer is sealed.
        self.mutual_auth()
        self.assertTrue(self.phone_client.authenticated(
            self.laptop.public_key.hex()))
        self.assertTrue(self.laptop_client.authenticated(
            self.phone.public_key.hex()))
        out = self.phone_client.request_direct(
            self.laptop.public_key.hex(), "192.168.1.50", 8765)
        self.assertEqual(out["status"], "direct-offered")
        raw = json.dumps(self.router.mailboxes)
        self.assertNotIn("192.168.1.50", raw)  # sealed vs router
        got = self.laptop_client.poll()
        direct = [g["direct"] for g in got if g["kind"] == "direct"]
        self.assertEqual(direct[0]["ip"], "192.168.1.50")

    def test_direct_needs_per_node_approval(self):
        self.mutual_auth()
        with self.assertRaises(router_mod.RouterRefused):
            self.phone_client.request_direct(
                self.laptop.public_key.hex(), "192.168.1.50", 8765)

    def test_failed_auth_rate_limited_and_audited(self):
        challenge = router_mod.make_challenge(
            self.laptop, self.phone.public_key.hex(), now=NOW)
        bad = router_mod.respond_challenge(Identity(777), challenge)
        for _ in range(5):
            self.assertFalse(self.laptop_client.complete_handshake(
                challenge, bad))
        self.assertTrue(self.laptop_client.rate.blocked(
            bad["public_key"]))
        self.assertIn("router_auth_failed", self.audit_log)


class RelayJobTests(RouterCase):
    def laptop_dispatch(self):
        transport = RepoTransport(self.root / "laptop")
        ledger = Ledger(self.root / "ledger.jsonl")
        dispatch = SignedDispatch(self.laptop, transport,
                                  ledger=ledger)
        return dispatch, transport, ledger

    def test_relay_job_phone_to_laptop_signed_result(self):
        self.mutual_auth()
        sent = create_mod.quick_create_remote(
            self.phone, self.phone_client,
            self.laptop.public_key.hex(),
            "render_batch", "pixel terminal garden at dawn", now=NOW)
        self.assertEqual(sent["status"], "relayed")
        self.assertTrue(sent["encrypted"])
        # Router sees no prompt plaintext.
        self.assertNotIn("pixel terminal garden",
                         json.dumps(self.router.mailboxes))
        got = self.laptop_client.poll()
        envelopes = [g["envelope"] for g in got
                     if g["kind"] == "envelope"]
        self.assertEqual(len(envelopes), 1)
        envelope = envelopes[0]
        self.assertEqual(envelope["payload"]["loras"][0]["name"],
                         "jtpixel-style")
        dispatch, transport, ledger = self.laptop_dispatch()
        jobs = RemoteJobs(dispatch,
                          allowlist=[self.phone.public_key.hex()])
        ran = []
        out = jobs.submit(
            envelope,
            handler=lambda e: ran.append(e["envelope_hash"])
            or {"images": 4}, now=NOW)
        self.assertEqual(out["status"], "done")
        self.assertEqual(ran, [envelope["envelope_hash"]])
        result = transport.results()[0]
        self.assertEqual(result["status"], "done")
        # Signed result relays back to the phone.
        result_env = env_mod.make_envelope(
            self.laptop, "custom",
            {"kind": "result_notice",
             "result_hash": result["result_hash"]}, now=NOW)
        self.laptop_client.send_envelope(
            self.phone.public_key.hex(), result_env)
        back = self.phone_client.poll()
        notices = [g["envelope"] for g in back
                   if g["kind"] == "envelope"]
        self.assertEqual(notices[0]["payload"]["result_hash"],
                         result["result_hash"])
        ok, _ = ledger.verify()
        self.assertTrue(ok)

    def test_deny_and_mute_drop_silently(self):
        envelope = create_mod.compose(
            self.phone, "research", "plants", now=NOW)
        for state in ("deny", "mute"):
            self.laptop_reg.set_state(
                self.phone.public_key.hex(), state,
                services=["jobs"])
            self.phone_client.send_envelope(
                self.laptop.public_key.hex(), envelope)
            self.assertEqual(self.laptop_client.poll(), [])
        self.assertIn("router_drop", self.audit_log)

    def test_service_permission_required(self):
        self.laptop_reg.set_state(
            self.phone.public_key.hex(), "allow", services=["chat"])
        envelope = create_mod.compose(
            self.phone, "research", "plants", now=NOW)
        self.phone_client.send_envelope(
            self.laptop.public_key.hex(), envelope)
        self.assertEqual(self.laptop_client.poll(), [])

    def test_replay_and_tamper_refused(self):
        envelope = create_mod.compose(
            self.phone, "research", "plants", now=NOW)
        self.phone_client.send_envelope(
            self.laptop.public_key.hex(), envelope)
        self.assertEqual(len(self.laptop_client.poll()), 1)
        self.phone_client.send_envelope(
            self.laptop.public_key.hex(), envelope)
        self.assertEqual(self.laptop_client.poll(), [])  # replay
        tampered = dict(envelope, payload={"topic": "evil"},
                        nonce="f" * 32)
        tampered["envelope_hash"] = env_mod.envelope_hash(tampered)
        self.phone_client.send_envelope(
            self.laptop.public_key.hex(), tampered, encrypt=False)
        self.assertEqual(self.laptop_client.poll(), [])

    def test_offline_queue_flush_with_backoff(self):
        self.router.online = False
        envelope = create_mod.compose(
            self.phone, "music_track", "slow carrier dawn", now=NOW)
        out = self.phone_client.send_envelope(
            self.laptop.public_key.hex(), envelope)
        self.assertEqual(out["status"], "offline-queued")
        flushed = self.phone_client.flush_outbox(now=NOW)
        self.assertEqual(flushed, {"sent": 0, "remaining": 1})
        # Backoff: not retried before next_try.
        self.router.online = True
        flushed = self.phone_client.flush_outbox(now=NOW + 10)
        self.assertEqual(flushed["sent"], 0)
        flushed = self.phone_client.flush_outbox(now=NOW + 3600)
        self.assertEqual(flushed, {"sent": 1, "remaining": 0})
        got = self.laptop_client.poll()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["envelope"]["payload"]["kind"],
                         "music_track")

    def test_payload_encryption_roundtrip_and_wrong_recipient(self):
        sealed = router_mod.encrypt_payload(
            self.laptop.public_key.hex(), b"signed envelope bytes")
        self.assertNotIn("signed envelope",
                         json.dumps(sealed))
        self.assertEqual(
            router_mod.decrypt_payload(self.laptop, sealed),
            b"signed envelope bytes")
        with self.assertRaises(Exception):
            router_mod.decrypt_payload(self.phone, sealed)


class QuickCreateTests(RouterCase):
    def test_templates_and_android_subset(self):
        kinds = {t["kind"] for t in create_mod.templates()}
        self.assertEqual(kinds, {"render_batch", "story_chapter",
                                 "music_track", "dev_task",
                                 "research", "image_edit",
                                 "web_research", "youtube_research",
                                 "media_edit", "html_edit"})
        android = {t["kind"]
                   for t in create_mod.templates(android=True)}
        self.assertNotIn("image_edit", android)
        self.assertNotIn("media_edit", android)
        self.assertIn("web_research", android)
        self.assertIn("render_batch", android)

    def test_render_defaults_jtpixel_moss_stack(self):
        envelope = create_mod.compose(
            self.laptop, "render_batch", "garden", now=NOW)
        payload = envelope["payload"]
        self.assertEqual(
            [l["name"] for l in payload["loras"]],
            ["jtpixel-style", "moss-uncensored"])
        self.assertEqual(payload["model"],
                         "moss-image-uncensored-q8")
        ok, reasons = env_mod.verify_envelope(envelope, now=NOW)
        self.assertTrue(ok, reasons)

    def test_story_r_rated_forced_local_adults_only(self):
        envelope = create_mod.compose(
            self.laptop, "story_chapter", "chapter 7",
            overrides={"rating": "r_rated", "provider": "openrouter",
                       "external_publish": True}, now=NOW)
        self.assertEqual(envelope["payload"]["provider"], "local")
        self.assertTrue(envelope["payload"]["adults_only"])
        self.assertNotIn("external_publish", envelope["payload"])

    def test_quick_create_local_executes_auto(self):
        transport = RepoTransport(self.root / "local")
        dispatch = SignedDispatch(self.laptop, transport)
        out = create_mod.quick_create_local(
            self.laptop, dispatch, "research", "moss gardens",
            handler=lambda e: {"brief": "done"}, now=NOW)
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["kind"], "research")

    def test_router_config_env_endpoint_no_secret(self):
        config = router_mod.router_config(
            {"CETI_ROUTER_URL": "https://relay.example.ca"})
        self.assertEqual(config["url"], "https://relay.example.ca")
        self.assertEqual(config["mode"], "relay")
        self.assertNotIn("token", {k for k in config
                                   if k != "token_env"})
        with self.assertRaises(ValueError):
            router_mod.HttpRouterTransport("http://evil.example.ca")


if __name__ == "__main__":
    unittest.main()
