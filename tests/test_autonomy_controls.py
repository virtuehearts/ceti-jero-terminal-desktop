"""Acceptance tests for autonomy approvals, recovery, shared stop and caps."""
import copy
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from node import envelope, policy, recovery
from node.autonomy import Writing, ROUTES
from node.autonomy_stop import SharedStop, DesktopChannel
from node.general_autonomy import GeneralAutonomy, sign_approval
from node.identity import Identity


def step(kind="research", minutes=1, tools=1, sim=0, tokens=10, **payload):
    return {"kind": kind, "payload": payload,
            "cost": {"minutes": minutes, "tool_calls": tools,
                     "sim_sats": sim, "tokens": tokens}}


class Crash(BaseException):
    pass


class ControlsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = Identity(11)
        self.jero = Identity(12)
        self.mya = Identity(13)
        self.stranger = Identity(14)
        self.pol = policy.load_policy()
        self.pol["trusted_approvers"] = {
            "jero": [self.jero.node_id], "mya": [self.mya.node_id]}
        self.policy_path = self.root / "policy.json"
        self.save_policy()
        self.channel = DesktopChannel()
        self.a = self.restart()
        self.a.configure(channel=DesktopChannel())

    def save_policy(self):
        self.policy_path.write_text(json.dumps(self.pol))

    def restart(self):
        return GeneralAutonomy(
            self.root, self.key, policy_path=self.policy_path,
            approval_channel=self.channel, cancel_grace=0.05)

    def task(self):
        return self.restart().status()["task"]

    def decision(self, tid, role="jero", who=None, change=None):
        idx = self.task()["completed"]
        req = self.a.approval_request(tid, idx)
        if change:
            change(req["binding"])
        return sign_approval(who or (self.jero if role == "jero" else self.mya),
                             req, role)

    def approve(self, tid, role="jero"):
        idx = self.task()["completed"]
        self.a.approve(tid, idx, self.decision(tid, role))

    def recover(self, tid, action):
        return self.restart().recover(tid, self.task(), action)

    def test_unsigned_and_untrusted_approvals_fail_closed(self):
        tid = self.a.queue("write code", [step("code")])
        h = {"code": Mock(return_value={"ok": True})}
        self.assertEqual(self.a.run(tid, h)["task"]["state"], "approval")
        idx = self.task()["completed"]
        for args in [(), (True,), ({"verdict": "approve"},)]:
            with self.assertRaises(ValueError):
                self.a.approve(tid, idx, *args)
        with self.assertRaises(ValueError):
            self.a.approve(tid, idx, self.decision(tid, who=self.stranger))
        decision = self.decision(tid)
        self.pol["trusted_approvers"] = {"mya": [], "jero": []}
        self.save_policy()
        with self.assertRaises(ValueError):
            self.a.approve(tid, idx, decision)
        self.a.run(tid, h)
        h["code"].assert_not_called()

    def test_binding_to_task_step_and_envelope(self):
        tid = self.a.queue("code", [step("code"), step("code")])
        changes = [
            lambda b: b.update(task_id="0" * 24),
            lambda b: b.update(step_index=1),
            lambda b: b.update(envelope_hash="0" * 64),
        ]
        for change in changes:
            with self.assertRaises(ValueError):
                self.a.approve(tid, 0, self.decision(tid, change=change))
        first = self.decision(tid)
        with self.assertRaises(ValueError):
            self.a.approve(tid, 1, first)
        other = copy.deepcopy(first)
        other["role"] = "mya"
        with self.assertRaises(ValueError):
            self.a.approve(tid, 0, other)
        self.a.approve(tid, 0, first)
        t = self.task()
        self.assertEqual(t["steps"][0]["approval"]["approver"], self.jero.node_id)
        self.assertEqual(t["steps"][0]["approval"]["role"], "jero")
        audit = [json.loads(x) for x in
                 (self.root / "node-state/sysop-audit.log").read_text().splitlines()]
        record = [x for x in audit if x["event"] == "autonomy.approve"][-1]
        self.assertEqual(record["envelope_hash"],
                         t["steps"][0]["envelope"]["envelope_hash"])
        self.assertEqual(record["approver"], self.jero.node_id)
        with self.assertRaises(ValueError):
            self.a.approve("different", 0, first)

    def test_changed_envelope_invalidates_recorded_approval(self):
        tid = self.a.queue("code", [step("code")])
        self.approve(tid)
        # Re-sign a different proposal to model a replaced checkpoint proposal.
        with self.a._tx() as (s, events):
            st = s["task"]["steps"][0]
            payload = dict(st["envelope"]["payload"], goal="changed")
            st["envelope"] = envelope.make_envelope(
                self.key, "dev_task", payload, cost=st["envelope"]["cost"])
            events.append("test_change")
        h = {"code": Mock(return_value={"ok": 1})}
        self.assertEqual(self.a.run(tid, h)["task"]["state"], "approval")
        h["code"].assert_not_called()

    def test_trust_is_rechecked_at_execution(self):
        tid = self.a.queue("code", [step("code")])
        self.approve(tid, "mya")
        self.pol["trusted_approvers"]["mya"] = []
        self.save_policy()
        h = {"code": Mock(return_value={"ok": 1})}
        self.assertEqual(self.a.run(tid, h)["task"]["state"], "approval")
        h["code"].assert_not_called()

    def test_jero_required_for_protected_work(self):
        for item in [step("research", destructive=True), step("skill")]:
            with self.subTest(item=item):
                tid = self.a.queue("protected", [item])
                h = {item["kind"]: Mock(return_value={"ok": 1})}
                self.a.run(tid, h)
                with self.assertRaises(ValueError):
                    self.a.approve(tid, 0, self.decision(tid, "mya"))
                with self.assertRaises(ValueError):
                    self.a.approve(tid, 0)
                h[item["kind"]].assert_not_called()
                self.approve(tid, "jero")
                self.assertEqual(self.a.run(tid, h)["task"]["state"], "done")
                h[item["kind"]].assert_called_once()

    def test_over_cap_approval_is_per_step(self):
        self.a.configure({"max_minutes": 10}, channel=DesktopChannel())
        tid = self.a.queue("research", [
            step(minutes=5), step(minutes=10), step(minutes=10)])
        h = {"research": Mock(return_value={"ok": 1})}
        out = self.a.run(tid, h)
        self.assertEqual(h["research"].call_count, 1)
        self.assertEqual(out["task"]["completed"], 1)
        with self.assertRaises(ValueError):
            self.a.approve(tid, 1, self.decision(tid, "mya"))
        with self.assertRaises(ValueError):
            self.a.approve(tid, 1, self.decision(
                tid, change=lambda b: b.update(overrun={})))
        self.approve(tid, "jero")
        out = self.a.run(tid, h)
        self.assertEqual(h["research"].call_count, 2)
        self.assertEqual(out["task"]["state"], "approval")
        self.assertTrue(out["task"]["over_cap"])
        self.approve(tid, "jero")
        self.assertEqual(self.a.run(tid, h)["task"]["state"], "done")

    def test_whatsapp_and_missing_origin_refused(self):
        tid = self.a.queue("protected", [step("research", destructive=True)])
        d = self.decision(tid)
        for origin in ("whatsapp", "WhatsApp", "WHATSAPP", " WhatsApp ",
                       "whats-app", "", None):
            with self.subTest(origin=origin):
                with self.assertRaises(ValueError):
                    self.a.approve(tid, 0, d, via=origin)
                with self.assertRaises(ValueError):
                    req = self.a.approval_request(tid, 0)
                    req["binding"]["origin"] = origin
                    signed = envelope.make_decision(
                        self.jero, req["envelope"], "approve", "jero",
                        reason=envelope.canonical(req["binding"]).decode())
                    self.a.approve(tid, 0, signed)
                with self.assertRaises(ValueError):
                    self.a.recover(tid, self.task(), "discard", channel=origin or "")
        untrusted_entry = GeneralAutonomy(
            self.root, self.key, policy_path=self.policy_path)
        with self.assertRaises(ValueError):
            untrusted_entry.approve(tid, 0, d, via="desktop")
        h = {"research": Mock(return_value={"ok": 1})}
        self.a.run(tid, h)
        h["research"].assert_not_called()

    def test_default_policy_file_is_reloaded(self):
        from node import general_autonomy
        with patch.object(general_autonomy, "POLICY_PATH", self.policy_path):
            runner = GeneralAutonomy(self.root, self.key)
            tid = runner.queue("research", [step(minutes=20)])
            self.pol["caps"]["research"]["auto_max_minutes"] = 5
            self.save_policy()
            h = {"research": Mock(return_value={"ok": 1})}
            out = runner.run(tid, h)
            self.assertEqual(out["task"]["state"], "approval")
            self.assertEqual(out["task"]["steps"][0]["tier"], "mya")
            h["research"].assert_not_called()
            self.policy_path.unlink()
            with self.assertRaises(ValueError):
                GeneralAutonomy(self.root, self.key)

    def test_idempotency_claim_and_stored_result(self):
        tid = self.a.queue("research", [step()])
        observed = []

        def handler(payload, context):
            observed.append(context.idempotency_key)
            with self.assertRaises(recovery.ReviewRequired):
                recovery.claim(self.root, context.envelope)
            return {"answer": 42}

        out = self.a.run(tid, {"research": handler})
        st = out["task"]["steps"][0]
        self.assertEqual(observed, [st["idempotency_key"]])
        self.assertEqual(st["result"], {"answer": 42})

    def test_repeated_claim_parks_without_calling(self):
        tid = self.a.queue("research", [step()])
        recovery.claim(self.root, self.task()["steps"][0]["envelope"])
        h = Mock(return_value={"ok": 1})
        out = self.a.run(tid, {"research": h})
        self.assertEqual(out["task"]["state"], "review")
        self.assertEqual(out["task"]["review_reason"], "claim_conflict")
        h.assert_not_called()

    def test_crash_boundaries(self):
        # After planning: no effect, normal run is allowed.
        tid = self.a.queue("research", [step()])
        effects = []

        def handler(_):
            effects.append(1)
            return {"effect": len(effects)}

        # Crash after reservation, before the result.
        def crashing(_):
            raise Crash()
        with self.assertRaises(Crash):
            self.a.run(tid, {"research": crashing})
        out = self.restart().run(tid, {"research": handler})
        self.assertEqual(out["task"]["state"], "running")
        self.assertEqual(effects, [])
        with self.assertRaises(ValueError):
            self.restart().discard(tid)
        self.recover(tid, "not_started")
        self.restart().run(tid, {"research": handler})
        self.assertEqual(effects, [1])
        self.restart().run(tid, {"research": handler})
        self.assertEqual(effects, [1])

        # Effect happened; result not recorded.
        tid = self.a.queue("research", [step()])
        def effect_then_crash(_):
            effects.append(2)
            raise Crash()
        with self.assertRaises(Crash):
            self.a.run(tid, {"research": effect_then_crash})
        self.restart().run(tid, {"research": handler})
        self.assertEqual(effects, [1, 2])
        with self.assertRaises(ValueError):
            self.recover(tid, "adopt")
        self.recover(tid, "discard")

        # Result journal written, checkpoint not committed.
        tid = self.a.queue("research", [step(), step("render")])
        original = self.a._save_journal

        def save_then_crash(record):
            original(record)
            raise Crash()
        with patch.object(self.a, "_save_journal", side_effect=save_then_crash):
            with self.assertRaises(Crash):
                self.a.run(tid, {"research": handler, "render": handler})
        self.assertEqual(effects, [1, 2, 1])
        with self.assertRaises(ValueError):
            self.recover(tid, "not_started")
        out = self.recover(tid, "adopt")
        self.assertEqual(out["task"]["completed"], 1)
        self.assertEqual(effects, [1, 2, 1])

        # Result checkpoint committed before stopping between steps.
        render = Mock(return_value={"rendered": True})
        self.restart().run(tid, {"research": Mock(side_effect=AssertionError),
                                 "render": render})
        render.assert_called_once()
        self.assertEqual(self.task()["state"], "done")

    def test_failure_after_effect_does_not_retry(self):
        tid = self.a.queue("research", [step()])
        effects = []

        def handler(_, context):
            effects.append(context.idempotency_key)
            raise RuntimeError("lost response")

        self.a.run(tid, {"research": handler})
        self.restart().run(tid, {"research": handler})
        self.assertEqual(len(effects), 1)
        with self.assertRaises(ValueError):
            self.a.discard(tid)
        snapshot = self.task()
        with self.assertRaises(ValueError):
            GeneralAutonomy(self.root, self.key).recover(
                tid, snapshot, "discard")
        wrong = copy.deepcopy(snapshot)
        wrong["calls"] += 1
        with self.assertRaises(ValueError):
            self.a.recover(tid, wrong, "discard")
        self.recover(tid, "not_started")
        self.a.run(tid, {"research": handler})
        self.assertEqual(effects, [effects[0], effects[0]])

    def test_active_handler_cannot_be_recovered_or_duplicated(self):
        tid = self.a.queue("research", [step()])
        checked = []

        def handler(_):
            snapshot = self.task()
            with self.assertRaises(ValueError):
                self.restart().recover(tid, snapshot, "discard")
            self.restart().run(tid, {"research": Mock(side_effect=AssertionError)})
            checked.append(True)
            return {"ok": 1}

        self.a.run(tid, {"research": handler})
        self.assertEqual(checked, [True])

    def test_final_checkpoint_is_bound_to_task(self):
        tid = self.a.queue("research", [step()])
        original = self.a._save_journal

        def replace_task(record):
            original(record)
            with self.a._tx() as (s, events):
                s["task"]["id"] = "f" * 24
                events.append("test_replace")

        with patch.object(self.a, "_save_journal", side_effect=replace_task):
            self.a.run(tid, {"research": lambda _: {"ok": 1}})
        t = self.task()
        self.assertEqual(t["id"], "f" * 24)
        self.assertEqual(t["completed"], 0)
        self.assertEqual(t["state"], "running")

    def test_dry_run_and_provider_mismatch_not_done(self):
        cases = [
            ({"dry_run": True}, "dry_run"),
            ({"status": "dry-run"}, "dry_run"),
            ({"detail": {"dry_run": True}}, "dry_run"),
            ({"ok": 1, "provider": "openrouter"}, "provider_mismatch"),
        ]
        for result, reason in cases:
            with self.subTest(result=result):
                tid = self.a.queue("research", [step()])
                out = self.a.run(tid, {"research": lambda _: result})
                self.assertEqual(out["task"]["state"], "review")
                self.assertEqual(out["task"]["completed"], 0)
                self.assertEqual(out["task"]["review_reason"], reason)
                with self.assertRaises(ValueError):
                    self.recover(tid, "adopt")
                self.recover(tid, "discard")

    def test_non_local_provider_requires_approval_and_confirmation(self):
        item = step()
        item["provider"] = "openrouter"
        tid = self.a.queue("research", [item])
        h = Mock(return_value={"ok": 1})
        self.assertEqual(self.a.run(tid, {"research": h})["task"]["state"],
                         "approval")
        self.approve(tid)
        out = self.a.run(tid, {"research": h})
        self.assertEqual(out["task"]["review_reason"], "provider_mismatch")

    def test_missing_handler(self):
        tid = self.a.queue("research", [step()])
        out = self.a.run(tid, {})
        self.assertEqual(out["task"]["state"], "no_handler_parked")
        self.assertEqual(out["task"]["steps"][0]["state"], "no_handler_parked")
        self.assertEqual(out["task"]["calls"], 0)
        out = self.a.run(tid, {"research": lambda _: {"ok": 1}})
        self.assertEqual(out["task"]["state"], "done")

    def test_shared_stop_persists_and_enabling_one_does_not_enable_other(self):
        w = Writing(self.root, self.key)
        w.configure(4, channel=DesktopChannel())
        wid = w.queue(ROUTES[0], "brief")
        tid = self.a.queue("research", [step()])
        self.a.kill()
        self.assertTrue(SharedStop(self.root, self.key).read()["stopped"])
        generate = Mock(return_value="text")
        Writing(self.root, self.key).run(wid, generate)
        generate.assert_not_called()
        self.assertFalse(w.status()["enabled"])

        w.configure(4, channel=DesktopChannel())  # explicit desktop enable of writing only
        h = Mock(return_value={"ok": 1})
        self.restart().run(tid, {"research": h})
        h.assert_not_called()

        w.configure()  # stopping writing stops general autonomy as well
        self.assertTrue(self.restart().status()["killed"])
        self.a.configure(channel=DesktopChannel())
        self.a.run(tid, {"research": h})
        h.assert_called_once()
        self.assertFalse(w.status()["enabled"])

    def test_stop_toggle_during_last_step_requires_review(self):
        self.a.cancel_grace = 3.0
        tid = self.a.queue("research", [step()])

        def handler(_):
            other = self.restart()
            other.kill()
            other.configure(channel=DesktopChannel())
            return {"saved": True}

        out = self.a.run(tid, {"research": handler})
        self.assertEqual(out["task"]["state"], "review")
        self.assertEqual(out["task"]["steps"][0]["result"], {"saved": True})
        h = Mock()
        self.a.run(tid, {"research": h})
        h.assert_not_called()
        self.assertEqual(self.recover(tid, "adopt")["task"]["state"], "done")

        w = Writing(self.root, self.key)
        w.configure(4, channel=DesktopChannel())
        wid = w.queue(ROUTES[0], "brief")
        calls = []

        def generate(*_):
            calls.append(1)
            if len(calls) == 3:
                SharedStop(self.root, self.key).stop()
            return "text"
        w.run(wid, generate)
        t = w.status()["task"]
        self.assertEqual(t["state"], "review stopped result")
        w.review(wid, t, "accept")
        self.assertEqual(w.status()["task"]["state"], "done")

    def test_lost_late_result_visible_after_restart(self):
        from node.mya_home import _plain_reason
        with patch.object(self.a, "_save_journal", side_effect=OSError("private")):
            self._late_worker()
        task = self.restart().status()["task"]
        self.assertEqual(task["state"], "review")
        self.assertIn("Late result unavailable", _plain_reason(task))
        self.assertNotIn("private", _plain_reason(task))

    def test_cancellation_timeout_parks(self):
        tid = self._late_worker()
        self.assertIsNotNone(self.a._load_journal(f"{tid}:0:1"))
        self.assertNotEqual(self.task()["state"], "done")

    def _late_worker(self):
        tid = self.a.queue("research", [step(), step("render")])
        release = threading.Event()
        cancelled = threading.Event()
        worker = []
        render = Mock()

        def handler(_, context):
            worker.append(threading.current_thread())
            self.a.kill()
            if context.cancelled.wait(30):
                cancelled.set()
            if not release.wait(30):
                raise AssertionError("review never released the worker")
            return {"late": True}

        try:
            out = self.a.run(tid, {"research": handler, "render": render})
            self.assertEqual(out["task"]["state"], "review")
            self.assertEqual(out["task"]["steps"][0]["state"], "cancel_timeout")
            self.assertTrue(cancelled.wait(15))
            self.assertTrue(worker[0].is_alive())
            render.assert_not_called()
            with self.assertRaises(ValueError):
                self.recover(tid, "not_started")
        finally:
            release.set()
            if worker:
                worker[0].join(30)
                self.assertFalse(worker[0].is_alive(), "late result did not finish")
        return tid

    def test_missing_costs_are_labelled_and_do_not_bypass_zero_caps(self):
        for cap in ("max_minutes", "max_sim_sats", "max_tool_calls", "max_tokens"):
            with self.subTest(cap=cap):
                self.a.configure({cap: 0}, channel=DesktopChannel())
                tid = self.a.queue("research", [{"kind": "research"}])
                st = self.task()["steps"][0]
                self.assertIn("minutes", st["estimated_costs"])
                self.assertEqual(st["envelope"]["cost"]["minutes"], 30)
                h = Mock(return_value={"ok": 1})
                out = self.a.run(tid, {"research": h})
                self.assertEqual(out["task"]["state"], "approval")
                h.assert_not_called()
                self.a.discard(tid)
                self.a.configure({cap: 100}, channel=DesktopChannel())

    def test_invalid_costs_rejected(self):
        for value in (-1, float("nan"), float("inf"), True, "1"):
            with self.assertRaises(ValueError):
                self.a.queue("research", [step(minutes=value)])

    def test_lowered_live_and_policy_caps_stop_next_step(self):
        for change in ("live", "policy"):
            with self.subTest(change=change):
                self.a.configure({"max_tool_calls": 16, "max_minutes": 240}, channel=DesktopChannel())
                self.pol["caps"].pop("general_autonomy", None)
                self.save_policy()
                tid = self.a.queue("research", [step(), step("render")])

                def first(_):
                    if change == "live":
                        # Change stored cap without changing the local epoch,
                        # isolating the cap check itself.
                        with self.a._tx() as (s, events):
                            s["caps"]["max_tool_calls"] = 1
                            events.append("test_cap")
                    else:
                        self.pol["caps"]["general_autonomy"] = {"max_minutes": 1}
                        self.save_policy()
                    return {"ok": 1}

                render = Mock(return_value={"ok": 1})
                out = self.a.run(tid, {"research": first, "render": render})
                self.assertEqual(out["task"]["completed"], 1)
                self.assertEqual(out["task"]["state"], "approval")
                render.assert_not_called()
                self.a.discard(tid)

    def test_queued_caps_cannot_be_raised(self):
        self.a.configure({"max_tool_calls": 1}, channel=DesktopChannel())
        tid = self.a.queue("research", [step(), step()])
        self.a.configure({"max_tool_calls": 10}, channel=DesktopChannel())
        h = Mock(return_value={"ok": 1})
        out = self.a.run(tid, {"research": h})
        self.assertEqual(h.call_count, 1)
        self.assertEqual(out["task"]["state"], "approval")

    def test_measured_usage_parks_before_next_step(self):
        self.a.configure({"max_tokens": 100, "max_tool_calls": 3}, channel=DesktopChannel())
        tid = self.a.queue("research", [step(), step("render")])

        def handler(_, context):
            context.record_usage(tokens=101)
            context.cancelled.wait(1)
            return {"ok": 1}

        render = Mock(return_value={"ok": 1})
        out = self.a.run(tid, {"research": handler, "render": render})
        self.assertEqual(out["task"]["state"], "review")
        self.assertIn("tokens", out["task"]["steps"][0]["exceeded"])
        render.assert_not_called()

        self.recover(tid, "discard")
        tid = self.a.queue("research", [step(), step("render")])
        out = self.a.run(tid, {
            "research": lambda _: {"ok": 1, "usage": {"tool_calls": 4}},
            "render": render})
        self.assertEqual(out["task"]["review_reason"], "cap_exceeded")
        render.assert_not_called()

    def test_elapsed_time_limit(self):
        # Fractional live policy limit keeps the test short.
        self.pol["caps"]["general_autonomy"] = {"max_minutes": 0.002}
        self.save_policy()
        tid = self.a.queue("research", [step(minutes=0.001), step("render")])

        def handler(_, context):
            context.cancelled.wait(2)
            return {"late": False}

        render = Mock(return_value={"ok": 1})
        out = self.a.run(tid, {"research": handler, "render": render})
        self.assertEqual(out["task"]["state"], "review")
        render.assert_not_called()

    def test_shared_stop_tampering_fails_closed(self):
        self.a.kill()
        db = sqlite3.connect(self.root / "node-state/autonomy-stop.sqlite3")
        db.execute("UPDATE current SET body='{}'")
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            self.a.status()
        with self.assertRaises(ValueError):
            self.a.queue("research x")


if __name__ == "__main__":
    unittest.main()
