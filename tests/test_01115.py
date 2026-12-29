"""0.11.15: Neon app.py audit (lines 311-2103) regressions."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app


class FakeProc:
    def __init__(self):
        self.killed = False
        self.terminated = False
        self.pid = 999999

    def poll(self):
        return None if not (self.killed or self.terminated) else 0

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


class TestHigh(unittest.TestCase):
    def setUp(self):
        app.cancel.clear()
        app.proc = None
        app.loaded_model = None
        app.swap_state = "idle-unloaded"
        app._pending_reload = None

    def tearDown(self):
        app.cancel.clear()
        app.proc = None

    def test_render_cancel_skips_reload_and_unloads(self):
        app.loaded_model = "heretic-9b"
        app.last_load = {"cpu": False, "gpu": "auto",
                         "model_key": "heretic-9b",
                         "residency": "full-vram"}
        fake = FakeProc()
        app.proc = fake

        def boom(d):
            app.cancel.set()
            raise ValueError("Stopped")

        with mock.patch.object(app, "binary", side_effect=boom), \
                mock.patch.object(app, "start") as start, \
                mock.patch.object(app.VOICE, "enqueue"):
            with self.assertRaises(ValueError):
                app.render({"prompt": "a terminal"})
        start.assert_not_called()          # no reload on cancel
        self.assertTrue(fake.terminated)   # chat proc unloaded
        self.assertIsNone(app.proc)
        self.assertEqual(app.swap_state, "idle-unloaded")

    def test_start_cancel_mid_boot_kills_spawned(self):
        fake = FakeProc()
        app.cancel.set()
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(app, "RUN", pathlib.Path(temp)), \
                mock.patch.object(app, "binary", return_value="llama"), \
                mock.patch.object(app, "fetch", return_value="m.gguf"), \
                mock.patch.object(app.subprocess, "Popen",
                                  return_value=fake), \
                mock.patch("node.models.launch_args", return_value=[]):
            with self.assertRaises(ValueError):
                app.start(True)
        self.assertTrue(fake.terminated or fake.killed)
        self.assertIsNone(app.proc)

    def test_negative_content_length_and_bad_json_rejected(self):
        os.environ["MYA_WORKER_PORT"] = "0"
        # Bind an ephemeral port through the real server factory.
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        os.environ["MYA_WORKER_PORT"] = str(port)
        server = app.serve_worker_http()
        try:
            def post(raw, headers=None):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/remote/pair?x=1",
                    data=raw, method="POST",
                    headers=headers or {})
                try:
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code

            # Query string no longer 404s; wrong code = 401.
            self.assertEqual(post(b'{"code":"00000000"}'), 401)
            # Non-object JSON rejected, not masked as 401.
            self.assertEqual(post(b'[]'), 400)
            self.assertEqual(post(b'null'), 400)
            # Negative Content-Length: raw socket (urllib won't send).
            with socket.create_connection(("127.0.0.1", port),
                                          timeout=5) as sock:
                sock.sendall(
                    b"POST /remote/pair HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                    b"Content-Length: -1\r\n\r\n{}")
                resp = sock.recv(200).decode("latin1")
            self.assertIn("400", resp.splitlines()[0])
            # GET query string works.
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health?t=1",
                    timeout=5) as r:
                self.assertEqual(r.status, 200)
        finally:
            server.shutdown()
            os.environ["MYA_WORKER_PORT"] = "0"

    def test_command_center_reads_node_root(self):
        src = (ROOT / "app.py").read_text("utf8")
        body = src.split("def command_center_state():")[1]
        body = body.split("\nclass Bridge:")[0]
        self.assertIn('NODE_ROOT / "jobs" / kind', body)
        self.assertIn('NODE_ROOT / "node-state" / "ledger.jsonl"', body)
        self.assertIn('NODE_ROOT / "node-state" / "heartbeat.json"', body)
        self.assertNotIn('= ROOT / "jobs"', body)
        self.assertIn('"moss": swap_state == "rendering"', body)

    def test_run_scrubs_token_on_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = pathlib.Path(tmp)
            script = run_dir / "leak.py"
            script.write_text(
                "import os, time\n"
                "print(os.environ['KAGGLE_API_TOKEN'], flush=True)\n"
                "time.sleep(30)\n")
            env = dict(os.environ, KAGGLE_API_TOKEN="sekrit-token-123")
            with mock.patch.object(app, "RUN", run_dir):
                timer = threading.Timer(0.6, app.cancel.set)
                timer.start()
                try:
                    with self.assertRaises(ValueError):
                        app.run([sys.executable, str(script)], "leak",
                                timeout=30, env=env)
                finally:
                    timer.cancel()
            log = (run_dir / "job.log").read_text("utf8")
            self.assertNotIn("sekrit-token-123", log)
            self.assertIn("[private]", log)

    def test_agent_tool_validation(self):
        self.assertRaises(ValueError, app.tool,
                          {"tool": "read", "name": 5})
        self.assertRaises(ValueError, app.tool,
                          {"tool": "search", "query": None})
        d = {"route": "Local", "agent": True, "model": "",
             "turns": [{"role": "user", "content": "save it"}]}
        with mock.patch.object(
                app, "complete",
                return_value='{"tool":"save","name":"x.md"}'):
            with self.assertRaises(ValueError):
                app.agent(d)
        with mock.patch.object(
                app, "complete",
                return_value='{"tool":"save","content":null}'):
            with self.assertRaises(ValueError):
                app.agent(d)

    def test_context_trimming_keeps_original_prompt(self):
        seen = {}

        def fake_complete(d, messages):
            seen["messages"] = messages
            return "ok"

        turns = [{"role": "user", "content": "ORIGINAL REQUEST " * 20}]
        for i in range(10):
            turns.append({"role": "assistant", "content": "x" * 900})
            turns.append({"role": "user", "content": f"follow {i} " * 90})
        d = {"route": "Local", "agent": False, "model": "",
             "turns": turns, "recall": False}
        with mock.patch.object(app, "complete", fake_complete):
            app.agent(d)
        joined = "\n".join(m["content"] for m in seen["messages"])
        self.assertIn("ORIGINAL REQUEST", joined)


class TestMediumLow(unittest.TestCase):
    def test_safe_reserved_names(self):
        for name in ("COM1.txt", "lpt9.md", "CON .txt", "aux.json"):
            with self.assertRaises(ValueError, msg=name):
                app.safe(name)
        self.assertEqual(app.safe("notes.md").name, "notes.md")

    def test_review_list_shape_no_station(self):
        with mock.patch.object(app, "station", None):
            self.assertEqual(app.review_list(),
                             {"rows": [], "total": 0, "shown": 0})

    def test_benchmark_fmt_allowlist(self):
        with self.assertRaises(ValueError):
            app.benchmark_export("../../evil")

    def test_fetch_missing_pin_plain_error(self):
        with self.assertRaises(ValueError) as ctx:
            app.fetch("no-such-asset")
        self.assertIn("assets.json", str(ctx.exception))

    def test_render_validates_prompt_before_unload(self):
        fake = FakeProc()
        app.proc = fake
        app.cancel.clear()
        with self.assertRaises(ValueError):
            app.render({"prompt": "  "})
        self.assertFalse(fake.terminated)
        app.proc = None

    def test_complete_validates_node_port_before_unload(self):
        fake = FakeProc()
        app.proc = fake
        with self.assertRaises(ValueError):
            app.complete({"route": "Node", "node": 99999}, [])
        with self.assertRaises(ValueError):
            app.complete({"route": "Node", "node": "abc"}, [])
        self.assertFalse(fake.terminated)
        app.proc = None
        # model None no longer crashes strip()
        with mock.patch.object(app, "cloud_reply", return_value="hi"):
            self.assertEqual(
                app.complete({"route": "AMD", "model": None}, []), "hi")

    def test_gallery_mime_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = pathlib.Path(tmp)
            (work / "a.jpg").write_bytes(b"\xff\xd8\xff")
            (work / "b.png").write_bytes(b"\x89PNG")
            with mock.patch.object(app, "WORK", work):
                meta = app.gallery_metadata()
                self.assertEqual(len(meta), 2)
                self.assertNotIn("src", meta[0])
                gal = app.gallery()
                by_name = {e["name"]: e for e in gal["entries"]}
                self.assertTrue(
                    by_name["a.jpg"]["src"].startswith(
                        "data:image/jpeg"))
                self.assertEqual(gal["total"], 2)

    def test_bridge_load_corrupt_and_persist_defaults(self):
        bridge = app.Bridge()
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "desktop.json"
            state.write_text("{corrupt", "utf8")
            with mock.patch.object(app, "STATE", state):
                self.assertEqual(bridge.load(), {})
                bridge.persist({"messages": [{"role": "user"}]})
                saved = json.loads(state.read_text("utf8"))
            self.assertEqual(saved["messages"], [{"role": "user"}])
            self.assertEqual(saved["queue"], [])
            self.assertEqual(saved["code"], "")
            self.assertIs(saved["cpuOnly"], False)

    def test_bridge_stop_race_safe(self):
        bridge = app.Bridge()
        app.proc = None
        bridge.stop()  # no proc: no AttributeError
        app.cancel.clear()

    def test_voice_control_volume_while_muted_no_interrupt(self):
        app.VOICE.set_muted(True)
        try:
            with mock.patch.object(app.VOICE, "interrupt") as vi, \
                    mock.patch.object(app.SPEECH, "interrupt") as si:
                app.handle({"action": "voiceControl", "volume": 0.5})
            vi.assert_not_called()
            si.assert_not_called()
            with mock.patch.object(app.VOICE, "interrupt") as vi:
                app.handle({"action": "voiceControl", "muted": False})
                app.handle({"action": "voiceControl", "muted": True})
            vi.assert_called()
        finally:
            app.VOICE.set_muted(False)

    def test_kaggle_launch_requires_code(self):
        with mock.patch.object(app, "addon", return_value="kaggle"):
            with self.assertRaises(ValueError):
                app.kaggle({"token": "t", "action": "launch",
                            "user": "jero"})

    def test_skill_export_name_validated_and_dead_actions_gone(self):
        src = (ROOT / "app.py").read_text("utf8")
        self.assertNotIn(
            'if a in ("remoteStatus", "remotePairingCode", '
            '"remoteCompose",\n            "skillList"', src)
        with self.assertRaises(ValueError):
            app.handle({"action": "skillExport", "name": "../evil"})

    def test_html_missing_asset_fallback(self):
        page = app.html()
        self.assertIn("ccPortrait", page)


if __name__ == "__main__":
    unittest.main()
