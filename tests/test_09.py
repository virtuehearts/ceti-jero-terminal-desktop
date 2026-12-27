"""0.9: 9B local model + render/chat swapping."""
import json
import unittest
from pathlib import Path

from node import hardware, models
from node.swap import SwapOrchestrator

ROOT = Path(__file__).resolve().parent.parent


class Test9BPin(unittest.TestCase):
    def test_pin_verified_shape(self):
        assets = json.loads((ROOT / "assets.json").read_text())
        url, sha, size = assets["Qwen3.5-9B-heretic-Q4_K_M.gguf"]
        self.assertIn("FadedRedStar/Qwen3.5-9B-heretic-GGUF/resolve/"
                      "df0a5cba", url)
        self.assertEqual(size, 5629109088)
        self.assertEqual(len(sha), 64)
        self.assertIn("mmproj-Qwen3.5-9B-heretic-Q8_0.gguf", assets)

    def test_selector_explicit(self):
        self.assertEqual(models.select("heretic-9b")["license"],
                         "apache-2.0")
        self.assertIn("fallback", hardware.WORKLOADS["heretic"]["label"])
        with self.assertRaises(ValueError):
            models.select("nope")

    def test_launch_args_modes(self):
        full = models.launch_args("heretic-9b", "full-vram",
                                  device="Vulkan0")
        self.assertIn("8192", full)
        self.assertIn("all", full)
        self.assertIn("q8_0", full)
        hybrid = models.launch_args("heretic-9b", "hybrid")
        self.assertIn("32768", hybrid)
        self.assertIn("24", hybrid)

    def test_budgets(self):
        b = hardware.budget("balanced")
        self.assertIn("heretic-9b", b["resident"])
        self.assertTrue(b["fits_vram"])
        self.assertTrue(b["ram_headroom_ok"])
        for mode in hardware.RESIDENCY_MODES.values():
            self.assertLessEqual(mode["vram_mb"],
                                 hardware.VRAM_TOTAL_MB)
        plan = hardware.eviction_plan(
            "moss", ["heretic-9b", "embeddinggemma", "pockettts"])
        self.assertIn("heretic-9b", plan["evict"])
        self.assertTrue(plan["fits"])
        chat = hardware.eviction_plan("heretic-9b", ["moss"])
        self.assertNotIn("moss", chat["evict"])  # never kills render


class TestSwap(unittest.TestCase):
    def make(self, fail_load=False, fail_render=False):
        events = []
        def load(m):
            events.append(("load", m))
            if fail_load:
                raise RuntimeError("oom")
        def unload():
            events.append(("unload",))
        orch = SwapOrchestrator(unload=unload, load=load,
                                announce=lambda s: events.append(("say", s)))
        return orch, events

    def test_batch_one_cycle_reload_warm(self):
        orch, events = self.make()
        orch.ensure_chat("heretic-9b")
        out = orch.run_renders([lambda: "a", lambda: "b", lambda: "c"])
        self.assertEqual(out["results"], ["a", "b", "c"])
        self.assertEqual(out["reloaded"], "heretic-9b")
        self.assertEqual(orch.state, "chat-loaded")
        kinds = [e[0] for e in events]
        self.assertEqual(kinds.count("unload"), 1)
        self.assertEqual(kinds.count("load"), 2)  # initial + reload

    def test_chat_demand_preempts_tail(self):
        orch, _ = self.make()
        orch.ensure_chat("heretic-9b")
        calls = {"n": 0}
        def demand():
            calls["n"] += 1
            return calls["n"] >= 2
        out = orch.run_renders([lambda: 1, lambda: 2, lambda: 3],
                               chat_demand=demand)
        self.assertEqual(out["results"], [1, 2])
        self.assertEqual(out["deferred"], 1)
        self.assertEqual(orch.state, "chat-loaded")

    def test_render_failure_recovers_chat(self):
        orch, _ = self.make()
        orch.ensure_chat("heretic-9b")
        def boom():
            raise RuntimeError("sd-cli died")
        with self.assertRaises(RuntimeError):
            orch.run_renders([boom])
        self.assertEqual(orch.state, "chat-loaded")
        self.assertIn("sd-cli", orch.last_error + "sd-cli")

    def test_load_failure_surfaces(self):
        orch, _ = self.make(fail_load=True)
        with self.assertRaises(RuntimeError):
            orch.ensure_chat("heretic-9b")
        self.assertEqual(orch.state, "failed")
        self.assertIn("oom", orch.label())

    def test_render_max_stays_unloaded(self):
        orch, _ = self.make()
        out = orch.run_renders([lambda: "x"], chat_model=None)
        self.assertIsNone(out["reloaded"])
        self.assertEqual(orch.state, "idle-unloaded")


if __name__ == "__main__":
    unittest.main()
