import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import laptop_proof as proof


class FollowUp(unittest.TestCase):
    def fixture(self):
        from node.identity import Identity
        from node.transport import RepoTransport
        from node.dispatch import SignedDispatch
        from node.wa_control import WhatsAppControl
        from node import policy
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        actor = Identity(123)
        bus = RepoTransport(tmp.name)
        pol = policy.load_policy()
        pol["trusted_approvers"]["jero"] = [actor.node_id]
        self.dispatch = SignedDispatch(actor, bus, policy=pol)
        self.phone = WhatsAppControl(identity=actor, transport=bus, policy=pol, paired_number="10001")
        self.actor, self.bus = actor, bus

    def test_gpu_unknown_reason_in_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(proof, "_gpu_name", create=True, side_effect=PermissionError("private")), \
                    patch.object(proof, "preflight", return_value=["fixture"]):
                proof.suite(folder, "real", 1)
            env = json.loads((folder/"suite.json").read_text())["environment"]
            self.assertIsNone(env["gpu"])
            self.assertEqual(env["gpu_error"], "PermissionError")
            self.assertNotIn("private", str(env))

    def test_failed_cleanup_blocks_suite(self):
        child = Mock(pid=4321)
        child.poll.return_value = None
        child.kill.side_effect = PermissionError("private")
        from contextlib import nullcontext
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(proof, "_probe_process", return_value=nullcontext(child)), \
                patch.object(proof, "_kill_tree", side_effect=PermissionError("private")), \
                patch.object(proof, "time", monotonic=Mock(side_effect=[0, 99999])), \
                patch.object(proof, "os", wraps=proof.os) as system:
            system.name = "posix"
            folder = Path(tmp)
            proof.suite(folder, "fixture", 1)
            row = json.loads((folder/"suite.json").read_text())
            self.assertEqual(row["status"], "cleanup-failed")
            self.assertEqual(row["active"], "native")

    def test_final_kill_denied(self):
        child = Mock(pid=4321)
        child.poll.return_value = None
        child.kill.side_effect = PermissionError("private")
        with patch.object(proof.os, "killpg", create=True), patch.object(proof.signal, "SIGKILL", 9, create=True), self.assertRaises(OSError):
            proof._kill_tree(child, grace=0)

    @patch("node.wa_bridge.time.sleep")
    def test_bridge_uncertain_until_reaped(self, sleep):
        from node.wa_bridge import WhatsAppBridge
        for method in ("stop", "unpair"):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as tmp:
                bridge = WhatsAppBridge(tmp, control=Mock())
                proc = bridge.proc = Mock()
                proc.poll.return_value = None
                proc.wait.side_effect = subprocess.TimeoutExpired("bridge", 5)
                proc.kill.side_effect = PermissionError("private")
                state = getattr(bridge, method)()
                self.assertEqual(state["state"], "cleanup_uncertain")
                self.assertNotIn("private", state["error"])
                self.assertIs(bridge.proc, proc)
                proc.poll.return_value = 0
                self.assertFalse(getattr(bridge, method)()["running"])

    def test_panel_categories_are_safe(self):
        from urllib.error import URLError, HTTPError
        from node.nodeb_panel import panel_state
        for error, category in [(URLError(ConnectionRefusedError("private")), "refused"),
                                (TimeoutError("private"), "timeout"),
                                (HTTPError("private", 403, "private", {}, None), "auth"),
                                (ValueError("private"), "other")]:
            with self.subTest(category=category):
                state = panel_state("present", "fixture", environ={}, fetcher=Mock(side_effect=error))
                self.assertEqual(state["error_category"], category)
                self.assertNotIn("private", str(state))

    def test_issue_1(self):
        from node import envelope
        from node.dispatch import DispatchRefused
        self.fixture()
        job = envelope.make_envelope(self.actor, "research", {"topic": "fixture"}, cost={"minutes": 5})
        self.bus.put_proposal(job)
        handler = Mock(return_value={})
        with self.assertRaises(DispatchRefused):
            self.dispatch.run("render_batch", {}, {}, handler, envelope=job)
        handler.assert_not_called()

    def test_issue_2(self):
        self.fixture()
        self.phone.policy["caps"]["kaggle_launch"]["mya_max_gpu_hours"] = 1
        reply = self.phone._queue("10001", "kaggle", "fixture")
        self.assertIn("local owner review", reply)
        self.assertNotIn("approve ", reply)
        self.assertFalse(self.bus.decisions())

    def test_issue_3(self):
        from node import envelope
        self.fixture()
        job = envelope.make_envelope(self.actor, "research", {"topic": "fixture"})
        self.bus.put_proposal(job)
        reply = self.phone.handle(dict(id="event", remoteJid="10001@s.whatsapp.net",
                                       fromMe=True, text="kill " + job["envelope_hash"][:16]))
        self.assertIn("does not stop", reply["text"])
        self.assertEqual(self.bus.decisions()[0]["verdict"], "reject")

    def test_issue_4(self):
        from node import envelope
        from node.dispatch import DispatchRefused
        self.fixture()
        job = envelope.make_envelope(self.actor, "research", {"topic": "fixture"}, cost={"minutes": 1})
        self.bus.put_proposal(job)
        self.bus.put_result(envelope.make_result(self.actor, job, "done", "preview", {"dry_run": True}))
        handler = Mock(return_value={})
        self.dispatch.run("research", {}, {}, handler, envelope=job)
        with self.assertRaises(DispatchRefused):
            self.dispatch.run("research", {}, {}, handler, envelope=job)
        handler.assert_called_once()

    def test_issue_5(self):
        import app
        from threading import Event
        stop = Event()
        stop.set()
        with patch.multiple(app, cancel=stop, swap_state="rendering", loaded_model=None,
                            _pending_reload={"model_key": "fixture"}), patch.object(app, "start") as start:
            with self.assertRaisesRegex(ValueError, "Stopped"):
                app.render({"prompt": "fixture"})
            self.assertIsNone(app._pending_reload)
            self.assertEqual(app.swap_state, "idle-unloaded")
            start.assert_not_called()

    def test_issue_6(self):
        self.fixture()
        with patch("node.worker.validate_budget", return_value=["unsupported model"]):
            reply = self.phone._queue("10001", "worker", "fixture")
        self.assertIn("Nothing was signed", reply)
        self.assertFalse(self.bus.proposals())

    def test_issue_7(self):
        self.fixture()
        self.phone.context["music"] = Mock(return_value=None)
        for cmd in ("music play", "music pause"):
            reply = self.phone.handle(dict(id=cmd, remoteJid="10001@s.whatsapp.net", fromMe=True, text=cmd))
            self.assertIn("not paired", reply["text"])

    def test_issue_8(self):
        from node import wa_bridge
        with tempfile.TemporaryDirectory() as tmp, patch.object(wa_bridge, "BRIDGE_DIR", Path(tmp)):
            (Path(tmp)/"node_modules").mkdir()
            launch = Mock(return_value=Mock(stdout=None))
            bridge = wa_bridge.WhatsAppBridge(tmp, node="fixture", popen=launch)
            self.assertIn("Install WhatsApp.cmd", bridge.start()["error"])
            launch.assert_not_called()

    def test_issue_9(self):
        from node.voice import VoiceQueue
        q = VoiceQueue(synthesize=lambda text: None)
        q.enqueue("briefing", kind="system")
        reply = q.enqueue("fixture", kind="reply", message_id="first")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            q.speak_next(kind="reply", seq=reply["seq"], message_id="first")
        self.assertEqual(q.history[-1]["state"], "failed")
        self.assertEqual(q.take()["text"], "briefing")

    def test_issue_10(self):
        from node.dispatch import DispatchRefused
        self.fixture()
        handler = Mock(return_value={})
        for provider, model, cost in [
                ("nvidia", "fixture", {"free_tier": True, "estimated_tokens": 5}),
                ("openrouter", "openrouter/free", {"free_tier": True}),
                ("amd", "fixture", {"estimated_tokens": 5})]:
            with self.subTest(provider=provider), self.assertRaises(DispatchRefused):
                self.dispatch.run("cloud_inference", {"provider": provider, "model": model},
                                  cost, handler, local_owner=True)
        handler.assert_not_called()

    def test_issue_11(self):
        from node import envelope, harness
        self.fixture()
        job = envelope.make_envelope(self.actor, "research", {"topic": "fixture"}, cost={"minutes": 1})
        self.bus.put_proposal(job)
        receipt = envelope.make_result(self.actor, job, "failed", "fixture")
        self.bus.put_result(receipt)
        def beat():
            return harness.run_once(self.bus.root, self.actor, self.bus)["heartbeat"]
        self.assertEqual(beat()["queued"], 0)
        self.bus.put_result(dict(receipt, status="done"))
        self.assertEqual(beat()["queued"], 1)
        self.bus.put_result(envelope.make_result(self.actor, job, "done", "ok"))
        self.assertEqual(beat()["completed"], 1)
        self.assertIsNone(beat()["ledger_ok"])

    def test_issue_12(self):
        from tools.package_release import iter_release_files
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("node/identity.py", "node/scratch.py", "tools/local.json"):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text("fixture")
            self.assertEqual([p.as_posix() for p, _ in iter_release_files(root)],
                             ["node/identity.py"])

    def test_issue_13(self):
        import runtime_check as health
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kaggle.exe"
            path.touch()
            with patch.object(health.sys, "version_info", (3, 12)), \
                    patch.object(health.sys, "executable", str(path.with_name("python.exe"))), \
                    patch.object(health.metadata, "version", return_value="2.2.6"):
                with self.assertRaisesRegex(RuntimeError, "Kaggle"):
                    health.check("kaggle")

    def test_delete_then_stop(self):
        from node.wa_bridge import WhatsAppBridge
        self.fixture()
        bridge = WhatsAppBridge(self.bus.root, control=Mock())
        bridge.session_dir.mkdir(parents=True)
        with patch("shutil.rmtree", side_effect=PermissionError):
            warning = bridge.unpair()
        self.assertIn("Retry unpairing", warning["error"])
        self.assertEqual(bridge.stop(), warning)
        bridge = WhatsAppBridge(self.bus.root, control=Mock())
        self.assertEqual(bridge.start(), warning)
        self.assertEqual(bridge.unpair()["error"], "")
        self.assertFalse(bridge.session_dir.exists())

    def dashboard(self):
        import app
        station = Mock(home=self.bus.root)
        station.listing.return_value = {"jobs": [{"state": "queued"}]}
        with patch.object(app, "station", station), patch.object(app, "NODE_ROOT", self.bus.root), \
                patch("node.identity.identity_status", return_value=dict(
                    node_id=self.actor.node_id, status="ok", fingerprint="fixture")), \
                patch.object(app, "signed_dispatch", return_value=self.dispatch):
            return app.command_center_state()

    def test_desktop_queue(self):
        self.fixture()
        state = self.dashboard()
        self.assertEqual(state["queued"], 1)
        self.assertIn("1 job queued", str(state["briefing"]))
        self.assertNotIn("Queue is clear", str(state["briefing"]))

    def test_expired_completion(self):
        from node import envelope, harness
        self.fixture()
        job = envelope.make_envelope(self.actor, "research", {"topic": "fixture"},
                                     cost={"minutes": 1}, now=1000)
        self.bus.put_proposal(job)
        self.bus.put_result(envelope.make_result(self.actor, job, "done", "ok", now=1001))
        beat = harness.run_once(self.bus.root, self.actor, self.bus, desktop_queued=1)["heartbeat"]
        state = self.dashboard()
        for key, expected in (("completed", 1), ("queued", 1), ("pending", 0)):
            self.assertEqual(beat[key], expected)
            self.assertEqual(beat[key], state[key])

    def test_paid_budget(self):
        from node.dispatch import DispatchRefused
        self.fixture()
        folder = self.bus.root / "runtime" / "vault"
        folder.mkdir(parents=True)
        config = folder / "cloud.json"
        route = dict(provider="nvidia", model="fixture", request_hash="a"*64, max_tokens=4)
        handler = Mock(return_value=dict(provider="nvidia", model="fixture",
                                         usage=dict(prompt_tokens=6, completion_tokens=4)))
        def run():
            return self.dispatch.run("cloud_inference", route, {"estimated_tokens": 10},
                                     handler, local_owner=True)
        # Synthetic fixture prices only, in USD per million tokens.
        price = dict(verified=True, input=1, output=2)
        for ceiling, entry in [(None, price), (1, {}), (1, dict(price, verified=False)),
                               (1, dict(price, input=-1)), (0.000013, price)]:
            config.write_text(json.dumps(dict(ceiling_usd=ceiling, prices={"nvidia": {"fixture": entry}})))
            with self.assertRaisesRegex(DispatchRefused, "parked"):
                run()
        handler.assert_not_called()
        config.write_text(json.dumps(dict(ceiling_usd=0.000014, prices={"nvidia": {"fixture": price}})))
        receipt = run()[2]["detail"]
        self.assertEqual(receipt["actual_nano_usd"], 14000)
        with self.assertRaisesRegex(DispatchRefused, "remaining"):
            run()
        handler.assert_called_once()

    def test_vault_reservation(self):
        from node import cloud_budget, envelope
        from node.vault import VaultStore
        self.fixture()
        store = VaultStore(self.bus.root)
        body = dict(model="fixture", max_tokens=10)
        route = dict(provider="nvidia", model="fixture", request_hash=envelope.sha256_hex(body),
                     max_tokens=10)
        job = envelope.make_envelope(self.actor, "cloud_inference", route,
                                     cost=dict(estimated_tokens=len(json.dumps(body).encode())+10))
        fixture = dict(input=1, output=2, verified=True)
        (store.root / "cloud.json").write_text(json.dumps(
            dict(ceiling_usd=1, prices={"nvidia": {"fixture": fixture}})))
        with self.assertRaisesRegex(ValueError, "Missing reservation"):
            store.request("nvidia", "/v1/chat/completions", body)
        reservation = cloud_budget.reserve(store.root, job)
        ref = reservation[0]
        with self.assertRaisesRegex(ValueError, "Invalid"):
            store._consume_paid("nvidia", dict(body, max_tokens=11), ref)
        store._consume_paid("nvidia", body, ref)
        with self.assertRaisesRegex(ValueError, "consumed"):
            store._consume_paid("nvidia", body, ref)
        with self.assertRaises(ValueError):
            cloud_budget.settle(store.root, reservation, {"usage": {}})
        with self.assertRaisesRegex(ValueError, "unresolved"):
            cloud_budget.reserve(store.root, job)
