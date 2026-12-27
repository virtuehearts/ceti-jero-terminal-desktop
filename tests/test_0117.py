"""0.11.7 Grok build round: autonomy helpers, Android harness,
GPU swap/thermal failure injection, WhatsApp honesty, a11y.

Grok's notes arrived without files/PRs, so the five assignments are
implemented here from his summary. Tiers stay outside the model;
WhatsApp never signs protected work; fixture numbers stay labelled.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import (android_proof, governor, planner, scheduler, speech,
                 swap, tools, voice, wa_control)


class Autonomy(unittest.TestCase):
    def test_subagent_within_budget_no_approval_flag(self):
        specs, problems = planner.subagent_proposal(
            {"kind": "research", "topic": "x", "minutes": 30},
            {"minutes": 60})
        self.assertEqual(problems, [])
        self.assertTrue(specs[0]["payload"]["subagent"])
        self.assertNotIn("approved", specs[0]["payload"])
        self.assertNotIn("tier", specs[0]["payload"])

    def test_subagent_over_budget_refused(self):
        specs, problems = planner.subagent_proposal(
            {"kind": "render", "images": 64, "gpu_hours": 4},
            {"images": 32, "gpu_hours": 3})
        self.assertEqual(specs, [])
        self.assertTrue(any("over budget" in p for p in problems))

    def test_subagent_needs_budget(self):
        self.assertEqual(planner.subagent_proposal(
            {"kind": "research", "topic": "x"}, {})[0], [])

    def test_natural_schedules(self):
        self.assertEqual(scheduler.parse_natural(
            "every 30 minutes research plants")["every_seconds"], 1800)
        self.assertEqual(scheduler.parse_natural(
            "daily at 09:00 render batch")["time"], "09:00")
        weekly = scheduler.parse_natural(
            "weekly monday 08:30 research x")
        self.assertEqual((weekly["dow"], weekly["time"]), (0, "08:30"))
        spec = planner.natural_schedule_proposal(
            "every 2 hours research node health")
        self.assertEqual(spec["job_type"], "schedule")
        self.assertNotIn("approved", spec["payload"])

    def test_natural_schedule_refusals(self):
        for text in ("every 1 minutes research x",
                     "daily at 09:00 publish the post",
                     "whenever research x", ""):
            with self.assertRaises(ValueError, msg=text):
                scheduler.parse_natural(text)

    def test_tool_audit(self):
        report = tools.audit()
        self.assertEqual(report["count"], len(tools.TOOLS))
        self.assertIn("shell", report["forbidden_absent"])
        self.assertTrue(all(r["tier"] and r["scope"]
                            for r in report["tools"]))


class AndroidHarness(unittest.TestCase):
    def test_fixture_never_validates(self):
        ok, problems = android_proof.validate_measurement(
            android_proof.fixture_record())
        self.assertFalse(ok)
        self.assertTrue(any("fixture" in p for p in problems))

    def test_thermal_log(self):
        summary = android_proof.parse_thermal_log(
            "t_s,temp_c,ram_mb\n0,40,900\n60,55,1400\nbad\n")
        self.assertEqual(summary["samples"], 2)
        self.assertEqual(summary["peak_temp_c"], 55)
        self.assertEqual(summary["bad_lines"], 1)

    def test_offline_queue(self):
        good = android_proof.check_offline_queue(
            [{"signature": "s", "nonce": "a"},
             {"signature": "s", "nonce": "b"}])
        self.assertTrue(good["ok"])
        bad = android_proof.check_offline_queue(
            [{"nonce": "a"}, {"signature": "s", "nonce": "a"},
             {"signature": "s", "nonce": "a"}])
        self.assertFalse(bad["ok"])
        self.assertEqual(len(bad["problems"]), 2)


class GpuFailureInjection(unittest.TestCase):
    def _orch(self, unload=lambda: None, load=lambda m: None,
              clock=None):
        ticks = iter(range(0, 100000, 10))
        return swap.SwapOrchestrator(
            unload, load, clock=clock or (lambda: next(ticks)))

    def test_render_oom_reloads_chat_and_raises(self):
        loaded = []
        orch = self._orch(load=loaded.append)
        orch.ensure_chat("9b")
        def oom():
            raise RuntimeError("CUDA out of memory")
        with self.assertRaises(RuntimeError):
            orch.run_renders([oom])
        self.assertEqual(orch.state, "chat-loaded")  # recovered warm
        self.assertEqual(loaded, ["9b", "9b"])  # initial + recovery

    def test_unload_timeout_fails_closed(self):
        times = iter([0, 100, 100, 100, 100, 100])
        orch = swap.SwapOrchestrator(
            lambda: None, lambda m: None,
            clock=lambda: next(times), unload_timeout_s=30)
        orch.state, orch.loaded_model = "chat-loaded", "9b"
        with self.assertRaises(TimeoutError):
            orch.run_renders([lambda: "img"])

    def test_load_failure_state_honest(self):
        def bad_load(model):
            raise RuntimeError("gguf missing")
        orch = self._orch(load=bad_load)
        with self.assertRaises(RuntimeError):
            orch.ensure_chat("9b")
        self.assertEqual(orch.state, "failed")
        self.assertIsNone(orch.loaded_model)
        self.assertIn("gguf missing", orch.label())

    def test_thermal_hysteresis_simulation(self):
        def reading(temp):
            return {"gpu": {"temp_c": temp, "power_w": 60},
                    "on_battery": False, "battery_pct": 90}
        decisions = governor.simulate(
            [reading(70), reading(86), reading(80), reading(77)])
        self.assertEqual([d["pause_renders"] for d in decisions],
                         [False, True, True, False])


class WhatsAppHonesty(unittest.TestCase):
    def test_stranger_silence_and_loop_guard(self):
        ctl = wa_control.WhatsAppControl(paired_number="14165550100")
        self.assertIsNone(ctl.handle(
            {"id": "1", "from": "19995550100", "text": "status"}))
        self.assertIsNone(ctl.handle(
            {"id": "2", "from": "14165550100",
             "text": "Mya // status"}))  # own reply echo
        reply = ctl.handle({"id": "3", "from": "14165550100",
                            "text": "help"})
        self.assertIn("Mya //", reply["text"])
        self.assertIsNone(ctl.handle(
            {"id": "3", "from": "14165550100", "text": "help"}))

    def test_ack_race_stale_clip_ignored(self):
        resident = speech.Resident(lambda: ["true"])
        resident.ack("a.wav", "playing", clip_id=1)
        resident.ack("b.wav", "playing", clip_id=2)
        resident.ack("a.wav", "ended", clip_id=1)  # stale
        self.assertEqual(resident.playing, "b.wav")
        resident.ack("b.wav", "ended", clip_id=2)
        self.assertIsNone(resident.playing)

    def test_mute_and_urgent_survive_interrupt(self):
        queue = voice.VoiceQueue()
        queue.set_muted(True)
        line = queue.enqueue("hello")
        self.assertEqual(line["state"], "muted")
        self.assertIsNone(queue.next_line())
        queue.set_muted(False)
        queue.enqueue("chatter")
        queue.enqueue("approval needed", kind="approval")
        dropped = queue.interrupt()
        self.assertEqual(dropped, 1)
        self.assertEqual(queue.take()["kind"], "approval")


class Accessibility(unittest.TestCase):
    def test_skip_link_landmark_focus(self):
        html = (ROOT / "index.html").read_text("utf8")
        self.assertIn('class="skip-link" href="#main"', html)
        self.assertIn('<main id="main" tabindex="-1">', html)
        self.assertIn(".skip-link:focus", html)
        self.assertIn(":focus-visible", html)
        self.assertIn("prefers-reduced-motion", html)


if __name__ == "__main__":
    unittest.main()
