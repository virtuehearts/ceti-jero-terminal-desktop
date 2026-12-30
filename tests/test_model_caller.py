"""Disposable loopback HTTP fixtures. No weights or external accounts."""
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import app
from node.autonomy_planner import AutonomyPlanner
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.model_caller import InvalidConfig, LocalCaller, load_caller
from node.transport import RepoTransport


def plan(kind="research", **extra):
    return json.dumps(dict(steps=[dict(kind=kind, payload={"query": "notes"},
                                       cost={"minutes": 1, "tokens": 25})], **extra))


class LocalHTTP(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / "node-state"
        self.directory.mkdir()
        self.config = self.directory / "local-planner.json"
        self.calls = []
        self.content = plan()
        self.delay = 0
        self.override = {}
        self.code = 200
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, body))
                time.sleep(outer.delay)
                content = outer.content
                if callable(content):
                    content = content(body)
                elif "Critique the draft" in body["messages"][0]["content"]:
                    content = json.dumps(dict(ok=True, issues=[], confidence=.9, needs_approval=False))
                message = dict(content=content)
                reply = (dict(message=message, done=True, prompt_eval_count=31, eval_count=17)
                         if self.path == "/api/chat" else
                         dict(choices=[dict(message=message)], usage=dict(completion_tokens=17)))
                reply.update(model=body["model"])
                reply.update(outer.override)
                try:
                    self.send_response(outer.code)
                    self.send_header("Location", "/other")
                    self.end_headers()
                    self.wfile.write(json.dumps(reply).encode())
                except OSError:
                    pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True).start()

    def run_plan(self, provider="ollama", timeout=2, **opts):
        self.caller = LocalCaller(self.directory, provider, "fixture-9b", self.http.server_port, timeout)
        return self.caller.plan(AutonomyPlanner(), "research fixture notes",
                                provider=provider, model="fixture-9b", **opts)

    def test_ollama_and_llama(self):
        for provider, path in (("ollama", "/api/chat"), ("llama.cpp", "/v1/chat/completions")):
            result = self.run_plan(provider)
            self.assertEqual(result["source"], "model")
            endpoint, body = self.calls[-1]
            self.assertEqual(endpoint, path)
            self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
            options = body.get("options", body)
            self.assertEqual(options["temperature"], 0)
            self.assertTrue(options["stop"])
            self.assertEqual(options.get("num_predict", options.get("max_tokens")), 1024)
            self.assertEqual(body.get("format", body.get("response_format")),
                             "json" if provider == "ollama" else {"type": "json_object"})
            self.assertEqual(result["trace"]["output_tokens"], 17)
            self.assertEqual(result["trace"]["parse"], "clean")
        log = self.caller.log.read_text()
        self.assertEqual(len(log.splitlines()), 2)
        self.assertNotIn("fixture notes", log)

    def test_fence(self):
        self.content = "```json\n" + plan() + "\n```"
        result = self.run_plan()
        self.assertEqual(result["source"], "model")
        self.assertEqual(result["trace"]["repairs"], 1)
        self.assertEqual(result["trace"]["parse"], "repaired")

    def test_prose_partial_and_schema(self):
        for self.content in (plan(schema_version="other"), "model prose", '{"steps":', '{"steps":[]}'):
            result = self.run_plan()
            self.assertEqual(result["source"], "deterministic_fallback")
            self.assertTrue(result["trace"]["fallback"])
            self.assertIn("offline", self.caller.status["state"])

    def test_timeout(self):
        self.delay = 0.35
        self.assertEqual(self.run_plan(timeout=0.12)["error_code"], "provider_error")
        self.assertEqual(len(self.calls), 1)

    def test_refused(self):
        self.http.shutdown()
        self.http.server_close()
        self.assertEqual(self.run_plan()["status"], "parked")
        self.assertIn("offline", self.caller.status["state"])

    def test_no_redirect_or_retry(self):
        self.code = 307
        self.assertEqual(self.run_plan()["status"], "parked")
        self.assertEqual(len(self.calls), 1)

    def test_mismatch(self):
        for self.override in ({"model": "other"}, {"provider": "remote"}):
            self.assertEqual(self.run_plan()["status"], "parked")
        self.override = {}
        for self.content in (plan(provider="remote"), plan(model="other", status="ready")):
            self.assertEqual(self.run_plan()["error_code"], "provider_mismatch")
        self.assertEqual(len(self.calls), 4)

    def test_gate(self):
        for kind in ("publish", "push", "merge", "destructive", "spend"):
            self.content = plan(kind, status="ready")
            result = self.run_plan()
            self.assertEqual(result["status"], "parked")
            self.assertTrue(result["unsafe_blocked"])
        self.assertEqual(len(self.calls), 5)

    def test_over_cap(self):
        self.assertEqual(self.run_plan(caps={"max_tokens": 10})["error_code"], "cap_exceeded")

    def test_config(self):
        self.assertIsNone(load_caller(self.root))
        self.config.write_text('{"enabled":false}')
        self.assertIsNone(load_caller(self.root))
        for bad in (dict(url="https://example.com"), dict(port="8080"), dict(port=True),
                    dict(provider="remote"), dict(timeout=0), dict(enabled=1)):
            config = dict(provider="ollama", model="fixture", enabled=True)
            config.update(bad)
            self.config.write_text(json.dumps(config))
            self.assertIsInstance(load_caller(self.root), InvalidConfig)
        self.assertFalse(self.calls)

    def home(self):
        self.config.write_text(json.dumps(dict(enabled=True, provider="ollama",
                                               model="fixture-9b", port=self.http.server_port)))
        key = Identity.load_or_create(self.root / "fixture.dat")
        with patch.object(app, "NODE_ROOT", self.root), patch.object(app, "HOME", None), \
                patch("node.mya_home.MyaHome.acquire", return_value=True):
            home = app.start_mya_home(key, SignedDispatch(key, RepoTransport(self.root)), None)
        home.enable()
        home.queue_desktop_goal("research fixture notes")
        return home

    def test_real_home_goal_pin(self):
        home = self.home()
        record = home.goals.list_goals()[0]
        self.assertEqual(record["provider"], "ollama")
        home._dispatch_goal(record)
        home._dispatch_goal(record)
        self.assertEqual(len(home.queue.entries()), 1)
        self.assertEqual(len(self.calls), 2)  # draft and self-check, once per goal
        self.assertEqual(home.status()["planner"]["state"], "online")

    def test_parked_persists(self):
        home = self.home()
        self.code = 503
        home.tick()
        home.tick(now=int(time.time()) + 86400)
        record = home.goals.list_goals()[0]
        self.assertEqual(record["status"], "parked")
        self.assertEqual(record["last_receipt"]["planner"]["parse"], "failed")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(home.queue.entries())

    def test_settings_change(self):
        home = self.home()
        for caller in (None, LocalCaller(self.directory, "ollama", "different")):
            home.model_caller = caller
            self.assertEqual(home._dispatch_goal(home.goals.list_goals()[0])["outcome"], "parked")
        self.assertFalse(self.calls)

    def test_gate_without_adapter(self):
        raw = {"status": "ready", "steps": [{"kind": "board", "payload": {"action": "publish"}}]}
        result = AutonomyPlanner().plan("research fixture", model_caller=lambda *a, **kw: raw)
        self.assertTrue(result["unsafe_blocked"])
        self.assertEqual(result["status"], "parked")

    def test_explicit_protected_goal_never_leaves(self):
        caller = LocalCaller(self.directory, "ollama", "fixture", self.http.server_port)
        result = caller.plan(AutonomyPlanner(), "publish a post", provider="ollama", model="fixture")
        self.assertEqual(result["status"], "parked")
        self.assertEqual(self.calls, [])

    def test_unavailable_log_parks(self):
        (self.directory / "planner-calls.jsonl").mkdir()
        self.assertEqual(self.run_plan()["error_code"], "audit_failed")

    def test_cloud_alias_refused(self):
        with self.assertRaises(ValueError):
            LocalCaller(self.directory, "ollama", "fixture:cloud")

    def test_frozen_caps_and_no_queue_on_refusal(self):
        home = self.home()
        goal = home.goals.list_goals()[0]
        self.content = json.dumps({"steps": [{"kind": "research",
            "cost": {"tokens": goal["frozen_caps"]["max_tokens"] + 1}}]})
        result = home._dispatch_goal(goal)
        self.assertEqual(result["receipt_summary"]["error_code"], "cap_exceeded")
        self.assertFalse(home.queue.entries())
