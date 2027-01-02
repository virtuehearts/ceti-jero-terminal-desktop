"""Offline contract checks. No live accounts, downloads, billing or GPU required."""

import json, unittest, tempfile, wave
from pathlib import Path
from unittest.mock import patch
import app


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        paths = patch.multiple(
            app, RUN=self.path, WORK=self.path, STATE=self.path / "state"
        )
        paths.start()
        self.addCleanup(paths.stop)
        self.api = app.Bridge()
        app.cancel.clear()

    def test_studio(self):
        for name in ("../config.md", "file.exe", "/etc/test.md", "a:b.md", "CON.txt"):
            with self.assertRaises(ValueError):
                app.safe(name)
        payload = dict(action="save", name="intro.md", content="Toronto")
        self.assertIn("text", self.api.execute(payload))
        self.assertIn("error", self.api.execute(payload))
        self.assertIn("Toronto", app.tool(dict(tool="search", query="toronto")))

    def test_loop(self):
        (self.path / "test.md").write_text("Moon")
        with patch.object(
            app,
            "complete",
            side_effect=[
                '{"tool":"read","name":"test.md"}',
                '{"tool":"answer","content":"Moon"}',
            ],
        ) as c:
            r = app.agent(
                dict(
                    route="Local",
                    agent=True,
                    turns=[dict(role="user", content="Read test.md")],
                )
            )
            self.assertEqual(r["text"], "Moon")
            self.assertIn("Moon", c.call_args.args[1][-1]["content"])

    def test_routing(self):
        from node.dispatch import SignedDispatch
        from node.identity import Identity
        from node.transport import RepoTransport
        from node.vault import DEFAULT_PROVIDERS

        bus = RepoTransport(self.path)
        dispatch = SignedDispatch(Identity(171), bus)
        folder = self.path / "runtime" / "vault"
        folder.mkdir(parents=True, exist_ok=True)
        fixture = dict(input=1, output=2, verified=True)
        prices = {provider: {"fixture": fixture} for provider in ("nvidia", "amd")}
        (folder / "cloud.json").write_text(json.dumps(dict(ceiling_usd=1, prices=prices)))
        with patch.object(app, "post", return_value="ok") as direct, \
                patch.object(app, "signed_dispatch", return_value=dispatch), \
                patch.object(app, "window", create=True) as desktop, \
                patch("node.vault.VaultClient") as client:
            desktop.create_confirmation_dialog.return_value = True
            request = client.return_value.request
            request.return_value = {"body": {"usage": dict(prompt_tokens=5, completion_tokens=1),
                          "choices": [{"message": {"content": "ok"}}]}}
            for route, provider, path in [
                ("OpenRouter", "openrouter", "/api/v1/chat/completions"),
                ("NVIDIA", "nvidia", "/v1/chat/completions"),
                ("AMD", "amd", "/v1/chat/completions"),
            ]:
                result = app.complete(dict(route=route, model="fixture"), [])
                self.assertEqual(result, "ok")
                self.assertEqual(request.call_args.args[:2], (provider, path))
                client.return_value.close.assert_called()
            self.assertEqual(DEFAULT_PROVIDERS["openrouter"]["host"], "openrouter.ai")
            self.assertEqual(DEFAULT_PROVIDERS["nvidia"]["host"], "integrate.api.nvidia.com")
            self.assertNotIn("amd", DEFAULT_PROVIDERS)
            direct.assert_not_called()
            app.complete(dict(route="Node"), [])
            self.assertEqual(direct.call_args.args[0], "http://127.0.0.1:8080/v1/chat/completions")
            with self.assertRaises(ValueError):
                app.complete(dict(route="AMD", url="http://example.org"), [])
            with self.assertRaises(ValueError):
                app.agent(dict(route="NVIDIA", agent=True))

    def test_state(self):
        data = dict(
            messages={},
            memory="CETI",
            autoRun=True,
            reduceHud=False,
            theme="dec",
            scratch="",
            language="python",
            desk="",
            deskName="file.md",
            schedule=None,
            cpuOnly=False,
            queue=["test"],
            code="1",
            node="8080",
            gpu="0",
            runs=[],
        )
        self.api.persist(dict(data, token="secret"))
        self.assertEqual(app.Bridge().load(), data)

    def test_kaggle(self):
        with (
            patch.object(app, "addon", return_value="kaggle"),
            patch.object(app, "run", return_value="ok") as r,
        ):
            k = app.kaggle(
                dict(
                    action="launch",
                    user="demo",
                    code="print(2)",
                    gpu=False,
                    internet=False,
                    token="privatevalue",
                )
            )
            path = r.call_args.args[0][-1]
            meta = json.loads((path / "kernel-metadata.json").read_text())
            self.assertEqual(k["id"], meta["id"])
            self.assertTrue(meta["is_private"])
            self.assertFalse(meta["enable_internet"])
            self.assertNotIn("privatevalue", (path / "mission.ipynb").read_text())
            self.assertNotIn("privatevalue", str(r.call_args.args))

    def test_assets(self):
        with wave.open(str(app.ROOT / "mya-03.wav")) as w:
            self.assertEqual(w.getframerate(), 24000)
        self.assertIn("data:image/webp", app.html())
        # 0.11.26: Astra PR #27 morning UI added ~16KB of CSS/JS;
        # 0.11.42: emotion-video state machine added ~4KB. Guard
        # raised rather than minifying readable source.
        # 0.11.45: shipped 8-loop emotion pack inlines ~1.24MB of
        # base64 WebM into the page (no local server in desktop
        # mode); guard raised to fit, pack presence asserted.
        page = app.html()
        self.assertIn("data:video/webm;base64,", page)
        self.assertLess(len(page.encode()), 3_400_000)

    def test_edit(self):
        p = self.path / "scene.md"
        p.write_bytes(b"Original")
        args = dict(name="scene.md", content="Edited")
        token = app.revise(dict(action="diff", **args))["token"]
        with self.assertRaises(ValueError):
            app.revise(dict(action="revise", token="old", **args))
        app.revise(dict(action="revise", token=token, **args))
        self.assertEqual(p.read_bytes(), b"Edited")
        self.assertEqual(
            next((self.path / "History").iterdir()).read_bytes(), b"Original"
        )

    def test_vm_proposal(self):
        with (
            patch.object(
                app, "complete", return_value='{"tool":"python","content":"print(42)"}'
            ),
            patch.object(app.chamber, "execute") as vm,
        ):
            self.assertEqual(
                app.agent(dict(route="Local", agent=True, turns=[]))["kind"], "python"
            )
            vm.assert_not_called()

    def test_gallery_sidecars(self):
        (self.path / "render1.png").write_bytes(b"\x89PNG fixture")
        (self.path / "render1.json").write_text(json.dumps({
            "schema": "ceti-image-sidecar/1", "image": "render1.png",
            "prompt": "pixel terminal", "seed": 42,
            "model": app.MOSS, "model_sha256": app.ASSETS[app.MOSS][1],
            "sampler": {"size": "512x512", "cfg": 3, "steps": 30}}))
        (self.path / "old.png").write_bytes(b"\x89PNG legacy")
        entries = {e["name"]: e for e in app.gallery()["entries"]}
        self.assertEqual(entries["render1.png"]["sidecar"]["seed"], 42)
        self.assertFalse(entries["render1.png"]["legacy"])
        self.assertTrue(entries["old.png"]["legacy"])
        self.assertIsNone(entries["old.png"]["sidecar"])

    def test_cancel(self):
        self.api.stop()
        with self.assertRaises(ValueError):
            app.check()


if __name__ == "__main__":
    unittest.main()
