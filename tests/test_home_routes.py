import unittest
import test_thinking_loop as fixture
from node.home_routes import apply, history, path, resolve
from node.local_chat import Conversation
from node.model_caller import InvalidConfig


class Routes(unittest.TestCase):
    def setUp(self):
        self.case = fixture.Loop()
        self.addCleanup(self.case.doCleanups)
        self.home = self.case.setup_home()
        self.chat = Conversation(self.home.root)
        self.config = dict(planner=True, chat=True, thinking=True, model="fixture", provider="ollama")

    def save(self, **changes):
        apply(self.home, self.chat, self.config | changes, lambda *_: True)

    def test_live_and_restart(self):
        self.save(provider="llama.cpp")
        self.assertEqual(self.chat.caller.port, 8080)
        self.assertTrue(self.home.model_caller.self_check)
        loader = lambda: self.home.identity
        self.assertEqual(resolve(self.home.root, loader, chat=True).provider, "llama.cpp")
        self.save(chat=False, planner=False, thinking=False, model="")
        self.assertIsNone(self.chat.caller)
        self.assertIsNone(resolve(self.home.root, loader))
        self.assertEqual(len(history(self.home.root, loader())), 2)

    def test_planner_lora_signed_enable(self):
        # The checkout has a pin but no weights. Exercise real file hashing
        # in the isolated home, including missing and corrupted bytes.
        import hashlib
        import json
        from node import loras
        manifest = loras.manifest_path(self.home.root)
        manifest.parent.mkdir(exist_ok=True)
        data = loras.load_manifest(loras._planner_root(self.home.root))
        pin = next(item for item in data["loras"] if item["name"] == loras.PLANNER_LORA)
        self.assertEqual(
            pin["sha256"],
            "cb97335d3692ee16cc644faa61dd6eaf92adaf8a76628bf73ce9813176b7b3b3")
        blob = b"fixture only, no model"
        pin["sha256"] = hashlib.sha256(blob).hexdigest()
        pin["files"]["gguf"] = "test-only.gguf"
        pin["size_bytes"] = len(blob)
        manifest.write_text(json.dumps(data), encoding="utf-8")
        weights = manifest.parent / "test-only.gguf"
        for invalid in (None, b"wrong"):
            if invalid:
                weights.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "download-required|hash-mismatch"):
                self.save(provider="llama.cpp", planner_lora=True,
                          model="Qwen3.5-9B-heretic-Q4_K_M.gguf")
        weights.write_bytes(blob)
        self.save(provider="llama.cpp", planner_lora=True,
                  model="Qwen3.5-9B-heretic-Q4_K_M.gguf")
        slot = self.home.model_caller.planner_lora
        self.assertEqual(slot["name"], "planner-9b-heretic")
        self.assertEqual(slot["sha256"], hashlib.sha256(blob).hexdigest())
        self.assertEqual(slot["launch_args"][0], "--lora")
        loader = lambda: self.home.identity
        again = resolve(self.home.root, loader)
        self.assertEqual(again.planner_lora["sha256"], slot["sha256"])
        for opts in [dict(provider="ollama", planner_lora=True),
                     dict(planner=False, thinking=False, planner_lora=True),
                     dict(provider="llama.cpp", planner_lora=1)]:
            with self.assertRaises(ValueError):
                self.save(**opts)

    def test_tamper(self):
        self.save()
        p = path(self.home.root)
        p.write_bytes(p.read_bytes().replace(b"fixture", b"altered"))
        self.assertIsInstance(resolve(self.home.root, lambda: self.home.identity), InvalidConfig)

    def test_refused(self):
        for opts in [dict(provider="remote"), dict(model="https://example.com"),
                     dict(planner=False), dict(port=8888), dict(chat=1), dict(host="elsewhere")]:
            with self.assertRaises(ValueError):
                self.save(**opts)
        with self.assertRaises(ValueError):
            apply(self.home, self.chat, self.config, lambda *_: False)
        with self.home._tick_lock, self.assertRaises(ValueError):
            self.save()
        self.assertFalse(path(self.home.root).exists())

    def test_single_checked_by_code(self):
        self.home.model_caller.self_check = False
        self.case.replies(fixture.draft(fixture.URL))
        self.home.tick()
        self.assertEqual(len(self.case.f.calls), 1)
        self.assertEqual(self.case.seen, [fixture.URL])

    def test_protected_before_http(self):
        self.home.model_caller.self_check = False
        result = self.home.thinking.start(dict(self.case.goal, goal="publish this"), self.home.model_caller)
        self.assertTrue(result["needs_approval"])
        self.assertFalse(self.case.f.calls)
