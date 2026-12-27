"""Neon trust-core audit regressions (policy/envelope/executor/WA).

Each test pins a confirmed bypass from the audit: NaN/negative caps,
field masking, schedule-repeat, claim-fence TOCTOU, SeenNonces race,
verify_decision/envelope gaps, WhatsApp prefix/prior-state, and the
trusted_approvers substring trap."""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from node import envelope as env
from node import policy
from node.executor import Executor, Refused, SeenNonces
from node.identity import Identity
from node.transport import RepoTransport
from node.wa_control import WhatsAppControl, normalize_number

NOW = 1_800_000_000


def ident(n):
    return Identity(n)


class PolicyCaps(unittest.TestCase):
    def tier(self, job_type, payload, cost):
        return policy.classify(
            {"job_type": job_type, "payload": payload, "cost": cost})[0]

    def test_nan_and_negative_escalate(self):
        for bad in (math.nan, math.inf, -math.inf, -10, "10", True):
            self.assertEqual(
                self.tier("research", {}, {"minutes": bad}), "jero", bad)
            self.assertEqual(
                self.tier("render_batch", {"images": bad}, {}), "jero", bad)
            self.assertEqual(
                self.tier("spend", {}, {"spend_usd": bad}), "jero", bad)
            self.assertEqual(
                self.tier("cloud_inference",
                          {"provider": "openrouter",
                           "model": "openrouter/free"},
                          {"estimated_tokens": bad, "free_tier": True}),
                "jero", bad)
            self.assertEqual(
                self.tier("kaggle_launch", {}, {"gpu_hours": bad}),
                "jero", bad)
            self.assertEqual(
                self.tier("qemu_worker",
                          {"vcpus": bad, "ram_mb": 2048,
                           "time_budget_minutes": 60}, {}),
                "jero", bad)

    def test_field_masking_takes_max(self):
        self.assertEqual(self.tier(
            "render_batch", {"images": 1}, {"images": 9999}), "jero")
        self.assertEqual(self.tier(
            "render_batch", {"images": 9999}, {"images": 1}), "jero")
        self.assertEqual(self.tier(
            "cloud_inference",
            {"provider": "openrouter", "model": "openrouter/free",
             "max_tokens": 999999},
            {"estimated_tokens": 1, "free_tier": True}), "jero")
        self.assertEqual(self.tier(
            "research", {"minutes": 99999}, {"minutes": 1}), "jero")
        self.assertEqual(self.tier(
            "qemu_worker",
            {"vcpus": 1, "ram_mb": 2048, "time_budget_minutes": 60},
            {"vcpus": 64}), "jero")
        self.assertEqual(self.tier(
            "qemu_worker",
            {"vcpus": 0, "ram_mb": 2048, "time_budget_minutes": 60},
            {}), "jero")

    def test_schedule_repeat_not_auto(self):
        self.assertEqual(self.tier(
            "schedule", {"action": "repeat", "approved_ref": "abc"}, {}),
            "mya")

    def test_unknown_job_type_defaults_jero(self):
        self.assertEqual(self.tier("future_job", {}, {}), "jero")

    def test_skill_write_omission_is_new_skill(self):
        self.assertEqual(self.tier("skill_write", {"skill": "x"}, {}),
                         "jero")
        self.assertEqual(self.tier(
            "skill_write", {"skill": "x", "new_skill": False}, {}), "jero")
        self.assertEqual(self.tier(
            "skill_write",
            {"skill": "x", "new_skill": False,
             "existing_skill_sha256": "a" * 64}, {}), "mya")

    def test_story_rating_normalised_and_routes_checked(self):
        for rating in ("R_RATED", "nsfw", "adult"):
            self.assertEqual(self.tier(
                "story_edit",
                {"rating": rating, "provider": "openrouter"}, {}),
                "jero", rating)
            self.assertEqual(self.tier(
                "story_edit",
                {"rating": rating, "endpoint": "https://x"}, {}),
                "jero", rating)
        self.assertEqual(self.tier(
            "story_edit", {"rating": "weird"}, {}), "jero")

    def test_trusted_approvers_string_is_not_substring(self):
        pol = policy.load_policy()
        pol["trusted_approvers"] = {"mya": "hubabc123", "jero": []}
        decision = {"verdict": "approve", "role": "mya",
                    "approver": "hubabc"}
        self.assertFalse(policy.decision_satisfies(decision, "mya", pol))
        decision = {"verdict": "reject", "role": "mya", "approver": ""}
        self.assertFalse(policy.denial_satisfies(decision, pol))

    def test_load_policy_rejects_bad_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps(
                {"trusted_approvers": {"mya": "hubabc"}}))
            with self.assertRaises(ValueError):
                policy.load_policy(path)
            path.write_text(json.dumps(
                {"caps": {"research": {"auto_max_minutes": -1}}}))
            with self.assertRaises(ValueError):
                policy.load_policy(path)


class EnvelopeStrict(unittest.TestCase):
    def setUp(self):
        self.me = ident(4242)
        self.e = env.make_envelope(
            self.me, "research", {"topic": "x"},
            cost={"minutes": 10}, now=NOW)

    def resign(self, body):
        body = copy.deepcopy(body)
        body["envelope_hash"] = env.sha256_hex(
            {k: v for k, v in body.items()
             if k not in ("signature", "envelope_hash")})
        body["signature"] = self.me.sign(env.canonical(
            {k: v for k, v in body.items() if k != "signature"}))
        return body

    def test_canonical_refuses_nan(self):
        with self.assertRaises(ValueError):
            env.canonical({"x": math.nan})
        with self.assertRaises(ValueError):
            env.make_envelope(self.me, "research", {"topic": "x"},
                              cost={"minutes": math.nan}, now=NOW)

    def test_verify_rejects_directly_signed_bypasses(self):
        # Cloud route bypass: sign an envelope make_envelope refuses.
        body = copy.deepcopy(self.e)
        body["job_type"] = "cloud_inference"
        body["payload"] = {"provider": "evil", "model": "m"}
        body["payload_hash"] = env.sha256_hex(body["payload"])
        ok, reasons = env.verify_envelope(self.resign(body), now=NOW)
        self.assertFalse(ok)
        self.assertTrue(any("provider" in r for r in reasons))
        # Secret-shaped cost key.
        body = copy.deepcopy(self.e)
        body["cost"] = {"openai_api_key": "sk-x"}
        ok, _ = env.verify_envelope(self.resign(body), now=NOW)
        self.assertFalse(ok)
        # Extra field, bad nonce, over-long TTL, bad depends_on.
        for mutate in (
                lambda b: b.update(extra_field=1),
                lambda b: b.update(nonce="a:b"),
                lambda b: b.update(nonce=""),
                lambda b: b.update(expires_at=NOW + 30 * 86400),
                lambda b: b.update(depends_on=["draft"]),
                lambda b: b.update(created_at="soon"),
                lambda b: b.update(
                    proposer_public_key=b["proposer_public_key"].upper()),
        ):
            body = copy.deepcopy(self.e)
            mutate(body)
            ok, _ = env.verify_envelope(self.resign(body), now=NOW)
            self.assertFalse(ok, body)

    def test_secret_key_variants(self):
        for key in ("api-key", "OpenAI_API_Key", "hf_token",
                    "authorization", "credential", "token"):
            with self.assertRaises(ValueError, msg=key):
                env.make_envelope(self.me, "research", {key: "x"},
                                  now=NOW)

    def test_verify_decision_strict(self):
        approver = ident(777)
        decision = env.make_decision(approver, self.e, "approve", "mya",
                                     now=NOW)
        self.assertTrue(env.verify_decision(decision, self.e)[0])
        # Tampered decision_hash.
        bad = copy.deepcopy(decision)
        bad["decision_hash"] = "0" * 64
        self.assertFalse(env.verify_decision(bad, self.e)[0])
        # None == None binding.
        self.assertFalse(env.verify_decision(
            {**decision, "envelope_hash": None},
            {"envelope_hash": None})[0])
        # Role outside mya/jero, decided after expiry, future-dated.
        for mutate in (
                lambda d: d.update(role="auto"),
                lambda d: d.update(decided_at=NOW + 90000),
                lambda d: d.update(extra=1),
        ):
            bad = copy.deepcopy(decision)
            mutate(bad)
            bad["decision_hash"] = env.sha256_hex(
                {k: v for k, v in bad.items()
                 if k not in ("signature", "decision_hash")})
            bad["signature"] = approver.sign(env.canonical(
                {k: v for k, v in bad.items() if k != "signature"}))
            self.assertFalse(env.verify_decision(bad, self.e)[0], bad)
        self.assertFalse(env.verify_decision(
            decision, self.e, now=NOW - 10000)[0])

    def test_make_decision_refuses_invalid_envelope(self):
        bad = copy.deepcopy(self.e)
        bad["payload"] = {"topic": "tampered"}
        with self.assertRaises(ValueError):
            env.make_decision(ident(777), bad, "approve", "mya", now=NOW)


class ExecutorFence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.transport = RepoTransport(self.root)
        self.laptop, self.mya = ident(111), ident(222)
        self.policy = policy.load_policy()
        self.policy["trusted_approvers"] = {
            "mya": [self.mya.node_id], "jero": []}

    def research(self, topic="x"):
        e = env.make_envelope(self.laptop, "research", {"topic": topic},
                              cost={"minutes": 10}, now=NOW)
        self.transport.put_proposal(e)
        return e

    def live(self, handler, **kw):
        return Executor(self.laptop, self.transport, policy=self.policy,
                        dry_run=False,
                        handlers={"research": handler}, **kw)

    def test_handler_failure_records_failed_result(self):
        e = self.research()
        def boom(envelope):
            raise RuntimeError("handler exploded")
        with self.assertRaises(RuntimeError):
            self.live(boom).execute(e, now=NOW + 5)
        results = self.transport.results()
        self.assertEqual([r["status"] for r in results], ["failed"])
        # Replay after failure refuses, no second handler run.
        with self.assertRaises(Refused):
            self.live(lambda env_: {"ok": True}).execute(e, now=NOW + 6)

    def test_veto_inside_fence_wins(self):
        e = self.research()
        # Veto lands after check() would have scanned: simulate by
        # recording it, then executing — check() itself must refuse.
        self.transport.put_decision(env.make_decision(
            self.mya, e, "reject", "mya", now=NOW))
        ran = []
        with self.assertRaises(Refused):
            self.live(lambda env_: ran.append(1) or {}).execute(
                e, now=NOW + 5)
        self.assertEqual(ran, [])

    def test_cloud_handler_must_report_route(self):
        e = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "openrouter", "model": "openrouter/free"},
            cost={"estimated_tokens": 100, "free_tier": True}, now=NOW)
        self.transport.put_proposal(e)
        live = Executor(self.laptop, self.transport, policy=self.policy,
                        dry_run=False,
                        handlers={"cloud_inference": lambda env_: {}})
        with self.assertRaises(Refused):
            live.execute(e, now=NOW + 5)
        self.assertEqual(self.transport.results()[0]["status"], "failed")

    def test_max_spend_validation(self):
        e = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "nvidia", "model": "m"},
            cost={"estimated_tokens": 100, "max_spend_usd": -1},
            now=NOW)
        executor = Executor(self.laptop, self.transport,
                            policy=self.policy)
        with self.assertRaises(Refused):
            executor.check(e, now=NOW + 5)

    def test_seen_nonces_reload_atomic_corrupt(self):
        path = self.root / "seen.json"
        e = self.research()
        first, second = SeenNonces(path), SeenNonces(path)
        first.check_and_mark(e)
        with self.assertRaises(Refused):
            second.check_and_mark(e)  # reload sees first's mark
        path.write_text("{corrupt")
        with self.assertRaises(Refused):
            SeenNonces(path)

    def test_poll_once_isolates_malformed(self):
        good = self.research("good")
        # Malformed proposal file alongside the good one.
        (self.root / "jobs" / "proposals" / "junk.json").write_text(
            json.dumps({"schema": "ceti-node-job/1"}))
        outcomes = Executor(self.laptop, self.transport,
                            policy=self.policy).poll_once(now=NOW + 5)
        by_outcome = {o["outcome"] for o in outcomes}
        self.assertIn("dry-run", by_outcome)
        self.assertIn("refused", by_outcome)
        self.assertEqual(
            [o for o in outcomes if o["envelope"] == good["envelope_hash"]]
            [0]["outcome"], "dry-run")


class WhatsAppTrust(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.transport = RepoTransport(Path(self.tmp.name))
        self.laptop = ident(111)
        self.policy = policy.load_policy()
        self.policy["trusted_approvers"] = {
            "mya": [self.laptop.node_id], "jero": []}
        self.control = WhatsAppControl(
            identity=self.laptop, transport=self.transport,
            policy=self.policy, paired_number="14165550123")

    def kaggle(self):
        e = env.make_envelope(self.laptop, "kaggle_launch",
                              {"kernel": "x"}, cost={"gpu_hours": 2},
                              now=NOW)
        self.transport.put_proposal(e)
        return e

    def test_short_prefix_refused(self):
        e = self.kaggle()
        reply = self.control._decide(
            "14165550123", e["envelope_hash"][:1], "approve", "",
            confirm=False)
        self.assertIn("too short", reply)
        self.assertEqual(self.transport.decisions(), [])

    def test_no_competing_decision(self):
        e = self.kaggle()
        # Clock is real time; envelope NOW is future-dated for WA.
        # Use a fresh envelope instead.
        e = env.make_envelope(self.laptop, "kaggle_launch",
                              {"kernel": "x"}, cost={"gpu_hours": 2})
        self.transport.put_proposal(e)
        first = self.control._decide(
            "14165550123", e["envelope_hash"][:16], "approve", "",
            confirm=False)
        self.assertIn("approved", first)
        second = self.control._decide(
            "14165550123", e["envelope_hash"][:16], "reject", "",
            confirm=False)
        self.assertIn("Already decided", second)
        self.assertEqual(len(self.transport.decisions()), 1)
        # Role stamped is the actual trusted role.
        self.assertEqual(self.transport.decisions()[0]["role"], "mya")

    def test_normalize_number_strict(self):
        self.assertEqual(normalize_number("14165550123@s.whatsapp.net"),
                         "14165550123")
        self.assertEqual(normalize_number("+1 (416) 555-0123"),
                         "14165550123")
        self.assertEqual(
            normalize_number("abc14165550123xyz@s.whatsapp.net"), "")
        self.assertEqual(normalize_number("14165550123@evil.example"), "")

    def test_seen_ids_evict_oldest(self):
        for i in range(2100):
            self.control._remember(self.control.seen_ids, f"m{i}")
        self.assertNotIn("m0", self.control.seen_ids)
        self.assertIn("m2099", self.control.seen_ids)

    def test_policy_none_fails_closed(self):
        control = WhatsAppControl(
            identity=self.laptop, transport=self.transport,
            paired_number="14165550123")
        reply = control._queue("14165550123", "research", "topic")
        self.assertIn("policy", reply)
        self.assertEqual(self.transport.proposals(), [])


if __name__ == "__main__":
    unittest.main()
