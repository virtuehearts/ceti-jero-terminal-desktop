"""Local signed dispatch and synthetic vault observations, no external accounts."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import app
from node import isolation, worker
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.ledger import Ledger
from node.transport import RepoTransport
from node.vault import VaultStore


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_chat_uses_vault_and_keeps_content_private(self):
        dispatch = SignedDispatch(Identity(195), RepoTransport(self.root),
                                  ledger=Ledger(self.root / "audit.jsonl"))
        with patch.object(app, "signed_dispatch", return_value=dispatch), \
             patch("node.vault.VaultClient") as client, patch.object(app, "progress"):
            client.return_value.request.return_value = {
                "body": {"choices": [{"message": {"content": "fixture-reply"}}]}}
            self.assertEqual(app.complete({"route": "OpenRouter"}, [{"content":"fixture-input"}]),
                             "fixture-reply")
            self.assertEqual(client.return_value.request.call_args.args[:2],
                             ("openrouter", "/api/v1/chat/completions"))
            client.return_value.close.assert_called_once()
        for p in [*self.root.rglob("*.json"), *self.root.rglob("*.jsonl")]:
            text = p.read_text()
            for forbidden in ("fixture-input", "fixture-reply", "Authorization"):
                self.assertNotIn(forbidden, text)

    def test_unconfirmed_cloud_cannot_use_vault(self):
        with patch("node.vault.VaultClient") as client:
            for route in ("AMD", "NVIDIA"):
                with self.assertRaisesRegex(ValueError, "approval"):
                    app.complete(dict(route=route, model="fixture", approved=True), [])
            with self.assertRaisesRegex(ValueError, "terminal"):
                app.complete(dict(route="OpenRouter", key="fixture"), [])
            client.assert_not_called()

    def test_gateway_rejects_reflected_value(self):
        store = VaultStore(self.root)
        response = Mock(status=200)
        response.read.return_value = json.dumps({"text":"fixture-canary"}).encode()
        opener = Mock()
        opener.return_value.__enter__ = Mock(return_value=response)
        opener.return_value.__exit__ = Mock(return_value=False)
        with patch.object(store, "_secret", return_value="fixture-canary"):
            with self.assertRaisesRegex(ValueError, "reflected"):
                store.request("openrouter", "/api/v1/chat/completions",
                              {"model": "openrouter/free"}, opener=opener)
        self.assertNotIn("fixture-canary", store.audit_file.read_text())

    def test_network_requires_explicit_opt_in(self):
        run = Mock()
        for options in (dict(runtime="docker", egress=True),
                        dict(runtime="docker", egress=True, owner_approved="yes"),
                        dict(Which=lambda _: None, owner_approved=True)):
            with self.assertRaises(ValueError):
                isolation.run_check(self.root, [self.root], runner=run, **options)
        run.assert_not_called()

    def test_container_execution_offline(self):
        run = Mock(return_value=Mock(stdout="", stderr="", returncode=0))
        isolation.run_check(self.root, [self.root], runtime="docker", runner=run)
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--network")+1], "none")
        self.assertEqual(set(run.call_args.kwargs["env"]), {"PATH"})

    def test_worker_payload_cannot_enable_nic(self):
        argv = worker.qemu_flags({"egress": True}, "fixture.qcow2")
        self.assertEqual(argv[argv.index("-nic")+1], "none")
        self.assertNotIn("-netdev", argv)

    def test_native_consent_precedes_signed_paid_request(self):
        bus = RepoTransport(self.root)
        dispatch = SignedDispatch(Identity(196), bus, ledger=Ledger(self.root / "audit.jsonl"))
        folder = self.root / "runtime" / "vault"
        folder.mkdir(parents=True, exist_ok=True)
        fixture = dict(input=1, output=2, verified=True)
        prices = {provider: {"fixture/model": fixture} for provider in ("nvidia", "amd")}
        (folder / "cloud.json").write_text(json.dumps(dict(ceiling_usd=1, prices=prices)))
        with patch.object(app, "signed_dispatch", return_value=dispatch), \
                patch.object(app, "window", create=True) as dialog, \
                patch("node.vault.VaultClient") as client, patch.object(app, "progress"):
            dialog.create_confirmation_dialog.return_value = False
            data = dict(route="NVIDIA", model="fixture/model")
            with self.assertRaises(ValueError):
                app.complete(data, [])
            client.assert_not_called()
            dialog.create_confirmation_dialog.return_value = True
            client.return_value.request.return_value = {
                "body": {"usage": dict(prompt_tokens=3, completion_tokens=1),
                         "choices": [{"message": {"content": "ok"}}]}}
            self.assertEqual(app.complete(data, []), "ok")
            self.assertEqual([d["role"] for d in bus.decisions()], ["jero"])
            self.assertEqual(len(bus.results()), 1)
