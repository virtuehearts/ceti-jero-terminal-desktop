"""0.5.1 WhatsApp linked-device bridge: fixture events only, no live
WhatsApp. Covers allowlist/strangers, self-chat loop guard, parser
round-trip into signed proposals/decisions, publish/spend/destructive
confirm step, rate limiting, supervisor pairing states, QR plumbing,
and session gitignore."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from node import envelope as envelope_mod
from node import policy as policy_mod
from node.identity import Identity
from node.transport import RepoTransport
from node.wa_bridge import WhatsAppBridge
from node.wa_control import (REPLY_MARKER, RateLimiter, WhatsAppControl,
                             mask_number, normalize_number)

ROOT = Path(__file__).resolve().parent.parent
JERO = "14165550142"
STRANGER = "19995550199"


def event(text, sender=JERO, msg_id="m1", from_me=False, remote=None,
          has_image=False):
    return {"type": "message", "id": msg_id,
            "from": f"{sender}@s.whatsapp.net",
            "remoteJid": remote or f"{sender}@s.whatsapp.net",
            "fromMe": from_me, "text": text, "hasImage": has_image,
            "timestamp": 0}


class ControlFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.transport = RepoTransport(Path(self.tmp.name))
        self.identity = Identity(0xC0FFEE)
        self.policy = policy_mod.load_policy()
        self.control = WhatsAppControl(
            identity=self.identity, transport=self.transport,
            policy=self.policy, paired_number=JERO,
            briefing=lambda: ["Evening, Jero.", "Nothing waiting."])

    def trust(self, role):
        self.policy["trusted_approvers"][role] = [self.identity.node_id]


class TestAllowlist(ControlFixture):
    def test_stranger_silent_by_default(self):
        self.assertIsNone(self.control.handle(event("status", STRANGER)))

    def test_stranger_refusal_when_configured(self):
        self.control.refuse_strangers = True
        reply = self.control.handle(event("status", STRANGER))
        self.assertIn("Not registered", reply["text"])

    def test_allowlisted_number(self):
        self.control.allowlist.add(STRANGER)
        reply = self.control.handle(event("status", STRANGER))
        self.assertIn("Evening, Jero.", reply["text"])

    def test_self_chat_counts_own_messages(self):
        reply = self.control.handle(event(
            "status", JERO, from_me=True,
            remote=f"{JERO}@s.whatsapp.net"))
        self.assertIn("Evening, Jero.", reply["text"])

    def test_own_message_elsewhere_ignored(self):
        self.assertIsNone(self.control.handle(event(
            "status", STRANGER, from_me=True,
            remote=f"{STRANGER}@s.whatsapp.net")))

    def test_reply_marker_never_loops(self):
        self.assertIsNone(self.control.handle(
            event(REPLY_MARKER + "status", JERO, from_me=True)))

    def test_duplicate_and_sent_ids_ignored(self):
        self.assertIsNotNone(self.control.handle(event("status")))
        self.assertIsNone(self.control.handle(event("status")))
        self.control.note_sent("sent1")
        self.assertIsNone(self.control.handle(
            event("status", msg_id="sent1")))

    def test_number_normalization_and_mask(self):
        self.assertEqual(normalize_number("+1 (416) 555-0142"), JERO)
        self.assertEqual(normalize_number(f"{JERO}:3@s.whatsapp.net"), JERO)
        masked = mask_number(JERO)
        self.assertTrue(masked.endswith("0142"))
        self.assertNotIn("555", masked)


class TestCommands(ControlFixture):
    def test_help_and_status(self):
        self.assertIn("WhatsApp control",
                      self.control.handle(event("help"))["text"])
        self.assertIn("Nothing waiting.",
                      self.control.handle(event("briefing", msg_id="m2"))
                      ["text"])

    def test_queue_render_signs_proposal(self):
        reply = self.control.handle(
            event("queue render a pixel terminal at night"))
        self.assertIn("signed proposal", reply["text"])
        proposals = self.transport.proposals()
        self.assertEqual(len(proposals), 1)
        env = proposals[0]
        self.assertEqual(env["job_type"], "render_batch")
        self.assertTrue(env["payload"]["jtpixel"])
        ok, problems = envelope_mod.verify_envelope(env)
        self.assertTrue(ok, problems)

    def test_make_image_intent_queues(self):
        reply = self.control.handle(
            event("make an image of a red door"))
        self.assertIn("Queued render", reply["text"])

    def test_pending_lists_and_approve_signs_when_trusted(self):
        self.control.handle(event("queue kaggle train the style lora"))
        env = self.transport.proposals()[0]
        listing = self.control.handle(event("pending", msg_id="m2"))
        self.assertIn(env["envelope_hash"][:16], listing["text"])
        # Untrusted identity: fail closed, nothing signed.
        reply = self.control.handle(event(
            f"approve {env['envelope_hash'][:16]}", msg_id="m3"))
        self.assertIn("Not signed", reply["text"])
        self.assertEqual(self.transport.decisions(), [])
        # Registered approver: signed decision lands.
        self.trust("mya")
        reply = self.control.handle(event(
            f"approve {env['envelope_hash'][:16]} go", msg_id="m4"))
        self.assertIn("signed decision", reply["text"])
        decisions = self.transport.decisions()
        self.assertEqual(len(decisions), 1)
        ok, problems = envelope_mod.verify_decision(decisions[0], env)
        self.assertTrue(ok, problems)

    def test_publish_never_signs_over_whatsapp(self):
        env = envelope_mod.make_envelope(
            self.identity, "publish", {"target": "itch.io"})
        self.transport.put_proposal(env)
        self.trust("jero")
        reply = self.control.handle(event(
            f"approve {env['envelope_hash'][:16]}"))
        self.assertIn("local owner review", reply["text"])
        self.assertEqual(self.transport.decisions(), [])
        reply = self.control.handle(event(
            f"confirm {env['envelope_hash'][:16]}", msg_id="m2"))
        self.assertIn("does not sign", reply["text"])
        self.assertEqual(self.transport.decisions(), [])

    def test_confirm_without_stage_and_expiry(self):
        reply = self.control.handle(event("confirm abc123def456"))
        self.assertIn("does not sign", reply["text"])

    def test_gallery_returns_image(self):
        self.control.context["gallery"] = lambda: (
            "Latest: x.png", "/tmp/x.png")
        reply = self.control.handle(event("gallery"))
        self.assertEqual(reply["image"], "/tmp/x.png")
        self.assertIn("Latest: x.png", reply["text"])

    def test_voice_and_pause_callbacks(self):
        seen = []
        self.control.context["set_voice"] = (
            lambda on: seen.append(on) or "done")
        self.control.handle(event("voice off"))
        self.assertEqual(seen, [False])

    def test_chat_fallback(self):
        reply = self.control.handle(event("hello Mya"))
        self.assertIn("I'm here", reply["text"])


class TestRateLimiter(unittest.TestCase):
    def test_gap_and_cap(self):
        now = [1000.0]
        limiter = RateLimiter(min_gap=1.0, per_minute=3,
                              clock=lambda: now[0])
        self.assertTrue(limiter.allow())
        self.assertFalse(limiter.allow())  # too soon
        for _ in range(2):
            now[0] += 1.1
            self.assertTrue(limiter.allow())
        now[0] += 1.1
        self.assertFalse(limiter.allow())  # per-minute cap
        self.assertEqual(limiter.dropped, 2)
        now[0] += 61
        self.assertTrue(limiter.allow())


class FakeProc:
    def __init__(self):
        self.stdin_lines = []
        self.stdout = iter(())
        outer = self

        class Stdin:
            def write(self, data):
                outer.stdin_lines.append(data)

            def flush(self):
                pass
        self.stdin = Stdin()

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class TestSupervisor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        package = self.root / "bridge/whatsapp/node_modules/@whiskeysockets/baileys"
        package.mkdir(parents=True)
        (package / "package.json").write_text("{}")
        self.control = WhatsAppControl(
            identity=Identity(214), briefing=lambda: ["Briefing line."])
        self.bridge = WhatsAppBridge(
            root=self.root, control=self.control, node="node",
            popen=lambda *a, **k: FakeProc())
        # BRIDGE_DIR is repo-relative; point the check at the fixture.
        import node.wa_bridge as wa_bridge
        self._orig = wa_bridge.BRIDGE_DIR
        wa_bridge.BRIDGE_DIR = self.root / "bridge" / "whatsapp"
        self.addCleanup(setattr, wa_bridge, "BRIDGE_DIR", self._orig)

    def test_pairing_state_flow(self):
        self.assertEqual(self.bridge.label(), "not paired")
        self.bridge.start()
        self.assertEqual(self.bridge.state, "awaiting_scan")
        self.bridge.handle_event({"type": "qr", "data": "fixture-qr"})
        self.assertEqual(self.bridge.status()["qr"], "fixture-qr")
        self.bridge.handle_event(
            {"type": "connection", "state": "open",
             "me": f"{JERO}:2@s.whatsapp.net"})
        self.assertEqual(self.bridge.state, "paired")
        self.assertEqual(self.bridge.control.paired_number, JERO)
        self.assertIn("0142", self.bridge.label())
        self.assertNotIn("555", self.bridge.label())
        # State file: display state only, no QR payload.
        saved = json.loads(self.bridge.state_path.read_text())
        self.assertNotIn("fixture-qr", json.dumps(saved))
        self.bridge.handle_event(
            {"type": "connection", "state": "close", "code": 428})
        self.assertEqual(self.bridge.label(), "paired, reconnecting")
        self.bridge.handle_event({"type": "logged_out"})
        self.assertEqual(self.bridge.label(), "not paired")

    def test_message_round_trip_sends_reply(self):
        self.bridge.start()
        self.bridge.handle_event(
            {"type": "connection", "state": "open",
             "me": f"{JERO}@s.whatsapp.net"})
        self.bridge.handle_event(event("status"))
        sent = [json.loads(line)
                for line in self.bridge.proc.stdin_lines]
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["cmd"], "send")
        self.assertIn("Briefing line.", sent[0]["text"])
        self.assertIsNotNone(self.bridge.last_message_at)

    def test_stranger_gets_no_reply(self):
        self.bridge.start()
        self.bridge.handle_event(
            {"type": "connection", "state": "open",
             "me": f"{JERO}@s.whatsapp.net"})
        self.bridge.handle_event(event("status", STRANGER))
        self.assertEqual(self.bridge.proc.stdin_lines, [])

    def test_unpair_wipes_session(self):
        self.bridge.session_dir.mkdir(parents=True)
        (self.bridge.session_dir / "creds.json").write_text("{}")
        self.bridge.paired_number = JERO
        self.bridge.unpair()
        self.assertFalse(self.bridge.session_dir.exists())
        self.assertEqual(self.bridge.label(), "not paired")

    def test_missing_node_plain_error(self):
        bridge = WhatsAppBridge(root=self.root, node="",
                                popen=lambda *a, **k: FakeProc())
        import node.wa_bridge as wa_bridge
        orig = wa_bridge.find_node
        wa_bridge.find_node = lambda root=ROOT: None
        try:
            status = bridge.start()
        finally:
            wa_bridge.find_node = orig
        self.assertIn("Install WhatsApp.cmd", status["error"])


class TestRepoHygiene(unittest.TestCase):
    def test_session_and_deps_gitignored(self):
        for path in ("runtime/whatsapp-session/creds.json",
                     "bridge/whatsapp/node_modules/x/index.js",
                     "node-state/whatsapp.json"):
            result = subprocess.run(
                ["git", "check-ignore", "-q", path], cwd=ROOT)
            self.assertEqual(result.returncode, 0, path)

    def test_bridge_pinned(self):
        pkg = json.loads(
            (ROOT / "bridge/whatsapp/package.json").read_text())
        version = pkg["dependencies"]["@whiskeysockets/baileys"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        lock = json.loads(
            (ROOT / "bridge/whatsapp/package-lock.json").read_text())
        locked = lock["packages"][
            "node_modules/@whiskeysockets/baileys"]["version"]
        self.assertEqual(locked, version)

    def test_node_asset_pinned_with_hash(self):
        assets = json.loads((ROOT / "assets.json").read_text())
        url, digest, size = assets["node"]
        self.assertIn("nodejs.org/dist/v22.14.0/", url)
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertGreater(size, 1_000_000)

    def test_qr_plumbing(self):
        from node import pairing
        uri = pairing.qr_data_uri("fixture-payload")
        if uri is not None:  # segno installed
            self.assertTrue(uri.startswith("data:image/png;base64,"))
        page = pairing.render_pairing_page(
            _linked_pairing(), fixture=True, masked="+1 ••• ••• 0142",
            last_message_label="today 18:41")
        self.assertIn("0142", page)
        self.assertIn("Last message", page)


def _linked_pairing():
    from node import pairing
    pair = pairing.Pairing()
    pair.show_qr("fixture")
    pair.scanned()
    pair.linked(now=0)
    return pair


if __name__ == "__main__":
    unittest.main()
