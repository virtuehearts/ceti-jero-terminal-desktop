"""0.9.2 trust/execution reliability — Astra review regressions.

Each test maps to a GitHub issue from Astra's 2026-12-26 review.
"""

import json
import tempfile
import unittest
from pathlib import Path

from node import envelope as env
from node import harness, heartbeat, planner, policy, scheduler, whatsapp
from node.dispatch import DispatchRefused, SignedDispatch
from node.executor import Executor, Refused
from node.identity import Identity
from node.transport import RepoTransport
from node.voice import VoiceQueue
from node.wa_control import WhatsAppControl
from node.worker import validate_budget
from tools.package_release import iter_release_files, package

NOW = 1_800_000_000
ROOT = Path(__file__).resolve().parent.parent


def ident(v):
    return Identity(v)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.transport = RepoTransport(self.root)
        self.laptop, self.mya, self.jero = ident(111), ident(222), ident(333)
        self.policy = policy.load_policy()
        self.policy["trusted_approvers"] = {
            "mya": [self.mya.node_id], "jero": [self.jero.node_id]}


class UnifiedDispatchTests(Base):
    def test_signed_image_job_end_to_end(self):
        # #1: one proposal, policy outcome, execution, signed result.
        dispatch = SignedDispatch(self.laptop, self.transport,
                                  policy=self.policy)
        detail, envelope, result = dispatch.run(
            "render_batch", {"prompt": "door", "images": 1},
            {"images": 1, "gpu_hours": 0.1},
            lambda e: {"name": "x.png", "src": "data:big"},
            local_owner=True, now=NOW)
        self.assertEqual(detail["name"], "x.png")
        self.assertEqual(len(self.transport.proposals()), 1)
        self.assertEqual(self.transport.results()[0]["status"], "done")
        self.assertNotIn("src", result["detail"])  # no blobs in record
        self.assertEqual(self.transport.pending(), [])
        # Duplicate execution refused.
        with self.assertRaises(DispatchRefused):
            dispatch.run("render_batch", {"images": 1}, {"images": 1},
                         lambda e: {}, envelope=envelope, now=NOW)

    def test_dispatch_honors_rejection_and_tier(self):
        dispatch = SignedDispatch(self.laptop, self.transport,
                                  policy=self.policy)
        e = env.make_envelope(self.laptop, "kaggle_launch",
                              {"kernel": "k"}, cost={"gpu_hours": 2},
                              now=NOW)
        self.transport.put_proposal(e)
        with self.assertRaises(DispatchRefused):  # mya tier, no approval
            dispatch.run("kaggle_launch", {}, {}, lambda env_: {},
                         envelope=e, now=NOW)
        self.transport.put_decision(
            env.make_decision(self.mya, e, "reject", "mya", now=NOW))
        with self.assertRaises(DispatchRefused):
            dispatch.run("kaggle_launch", {}, {}, lambda env_: {},
                         envelope=e, local_owner=True, now=NOW)
        self.assertEqual(self.transport.results()[0]["status"],
                         "rejected")


class WhatsAppTrustTests(Base):
    def control(self):
        return WhatsAppControl(
            identity=self.laptop, transport=self.transport,
            policy=self.policy, paired_number="14165550123")

    def event(self, text, msg_id="m1"):
        return {"id": msg_id, "from": "14165550123",
                "remoteJid": "14165550123", "text": text}

    def test_protected_never_signs_over_whatsapp(self):
        # #2: publish + policy-elevated (merge) stay pending locally.
        self.policy["trusted_approvers"]["jero"].append(
            self.laptop.node_id)
        for job_type, payload in (
                ("publish", {"target": "itch"}),
                ("github_upload", {"merge": True}),
                ("cloud_inference",
                 {"provider": "nvidia", "model": "unknown"})):
            e = env.make_envelope(self.laptop, job_type, payload,
                                  cost={"free_tier": True,
                                        "estimated_tokens": 10})
            self.transport.put_proposal(e)
            reply = self.control().handle(
                self.event(f"approve {e['envelope_hash'][:16]}",
                           msg_id=job_type))
            self.assertIn("local owner review", reply["text"], job_type)
        self.assertEqual(self.transport.decisions(), [])

    def test_rejection_records_and_stops_auto(self):
        # #3: trusted rejection persists; executor honors it for auto.
        self.policy["trusted_approvers"]["mya"].append(
            self.laptop.node_id)
        e = env.make_envelope(self.laptop, "render_batch",
                              {"images": 1}, cost={"images": 1})
        self.transport.put_proposal(e)
        reply = self.control().handle(
            self.event(f"reject {e['envelope_hash'][:16]} no"))
        self.assertIn("rejected", reply["text"])
        decisions = self.transport.decisions()
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["verdict"], "reject")
        executor = Executor(self.laptop, self.transport,
                            policy=self.policy, dry_run=False,
                            handlers={"render_batch": lambda e: {}})
        with self.assertRaises(Refused):
            executor.execute(e, decisions[0])

    def test_worker_budget_and_model(self):
        # #6: 60 minutes retained, supported model, mya tier.
        reply = self.control().handle(self.event("queue worker browse"))
        self.assertIn("tier=mya", reply["text"])
        payload = self.transport.proposals()[0]["payload"]
        self.assertEqual(payload["time_budget_minutes"], 60)
        self.assertEqual(validate_budget(payload), [])

    def test_music_not_paired_honest(self):
        # #7: no desktop callback -> no fake playback claim.
        reply = self.control().handle(self.event("music play"))
        self.assertIn("not paired", reply["text"])


class DryRunTests(Base):
    def test_dry_wake_mutates_nothing(self):
        # #4 + #11: proposals, schedule, heartbeat all untouched.
        sched = scheduler.Scheduler(self.root / "s.json")
        spec = scheduler.make_schedule(
            "x", "interval", {"kind": "research", "topic": "t"},
            every_seconds=60, now=100)
        spec["next_run"] = 160
        sched.add(spec)
        report = harness.run_once(
            self.root, self.laptop, self.transport,
            goal={"kind": "research", "topic": "t"}, scheduler=sched,
            dry_run=True, now=200)
        self.assertEqual(self.transport.proposals(), [])
        self.assertEqual(sched.schedules[0]["next_run"], 160)
        self.assertFalse(
            (self.root / "node-state" / "heartbeat.json").exists())
        self.assertEqual(len(report["due_schedules"]), 1)
        self.assertIsNone(report["heartbeat"]["ledger_ok"])
        self.assertEqual(report["heartbeat"]["ledger_state"], "unknown")

    def test_heartbeat_counts_separate(self):
        auto = env.make_envelope(self.laptop, "research",
                                 {"topic": "a"}, cost={"minutes": 5},
                                 now=NOW)
        mya = env.make_envelope(self.laptop, "kaggle_launch",
                                {"kernel": "k"}, cost={"gpu_hours": 1},
                                now=NOW)
        done = env.make_envelope(self.laptop, "research",
                                 {"topic": "b"}, cost={"minutes": 5},
                                 now=NOW)
        for e in (auto, mya, done):
            self.transport.put_proposal(e)
        self.transport.put_result(env.make_result(
            self.laptop, done, "done", "ok", {}, now=NOW))
        report = harness.run_once(self.root, self.laptop,
                                  self.transport, dry_run=True, now=NOW)
        self.assertEqual(report["heartbeat"]["pending"], 1)
        self.assertEqual(report["heartbeat"]["queued"], 1)

    def test_live_poll_refuses_dry_handlers(self):
        e = env.make_envelope(self.laptop, "research", {"topic": "x"},
                              cost={"minutes": 5}, now=NOW)
        self.transport.put_proposal(e)
        live = Executor(self.laptop, self.transport, policy=self.policy,
                        dry_run=False)
        outcomes = live.poll_once(now=NOW + 5)
        self.assertEqual(outcomes[0]["outcome"], "refused")
        self.assertIn("no live handler", outcomes[0]["reason"])
        self.assertTrue(self.transport.pending())


class CloudTests(Base):
    def test_unverified_route_refused_before_handler(self):
        # #10: handler must not run for unverified free claim.
        e = env.make_envelope(
            self.laptop, "cloud_inference",
            {"provider": "nvidia", "model": "unknown/free"},
            cost={"estimated_tokens": 100, "free_tier": True}, now=NOW)
        ran = []
        executor = Executor(
            self.laptop, self.transport, policy=self.policy,
            dry_run=False,
            handlers={"cloud_inference":
                      lambda env_: ran.append(1) or {}})
        decision = env.make_decision(self.jero, e, "approve", "jero",
                                     now=NOW)
        with self.assertRaises(Refused):
            executor.execute(e, decision, now=NOW + 5)
        self.assertEqual(ran, [])

    def test_research_local_by_default(self):
        self.assertEqual(
            [s["step"] for s in planner.plan(
                {"kind": "research", "topic": "x"})], ["research"])
        self.assertEqual(
            [s["step"] for s in planner.plan(
                {"kind": "research", "topic": "x",
                 "cloud_summary": True})],
            ["research", "summarize"])


class VoiceBindingTests(unittest.TestCase):
    def test_briefing_never_attaches_to_reply(self):
        # #9: system briefing queued first; reply consumes only itself.
        q = VoiceQueue(synthesize=lambda text: f"audio:{text}")
        q.enqueue("briefing", kind="system")
        line = q.enqueue("the reply", kind="reply", message_id="m1")
        spoken, audio = q.speak_next(kind="reply", seq=line["seq"])
        self.assertEqual(spoken["text"], "the reply")
        self.assertEqual(audio, "audio:the reply")
        spoken, _ = q.speak_next(kind="system")
        self.assertEqual(spoken["text"], "briefing")

    def test_synthesis_error_marks_failed(self):
        def boom(text):
            raise RuntimeError("tts down")
        q = VoiceQueue(synthesize=boom)
        q.enqueue("hi", kind="reply")
        with self.assertRaises(RuntimeError):
            q.speak_next(kind="reply")
        self.assertEqual(q.history[0]["state"], "failed")


class PackagingTests(Base):
    def test_allowlist_excludes_workspace_data(self):
        # #12: Studio output, job history, archive itself excluded.
        (self.root / "Studio").mkdir()
        (self.root / "Studio" / "secret.png").write_bytes(b"x")
        (self.root / "Studio" / "archive.md").write_text("a")
        (self.root / "app.py").write_text("x")
        (self.root / "out.zip").write_bytes(b"x")
        (self.root / "node").mkdir()
        (self.root / "node" / "x.py").write_text("x")
        names = {p.as_posix() for p, _ in iter_release_files(self.root)}
        self.assertIn("app.py", names)
        self.assertIn("Studio/archive.md", names)
        self.assertNotIn("Studio/secret.png", names)
        self.assertNotIn("out.zip", names)
        self.assertFalse(any(n.startswith("jobs/") and
                             n.endswith(".json") for n in names))

    def test_package_refuses_inside_source(self):
        with self.assertRaises(ValueError):
            package(self.root, self.root / "release.zip")


class SetupTests(unittest.TestCase):
    def test_core_setup_has_no_whatsapp(self):
        # #8: core components independent; WhatsApp is an optional
        # component behind its own installer (Astra PR #14), and a
        # verified core install carries the ready092 marker.
        core = (ROOT / "setup.ps1").read_text()
        self.assertIn("$Component -eq 'whatsapp'", core)
        self.assertIn("ready092", core)
        self.assertIn("torch==2.16.0+cpu", core)
        self.assertIn("numpy==2.5.5", core)
        self.assertFalse((ROOT / "setup-whatsapp.ps1").exists())
        for cmd, mode in (("Start CETI - Jero-terminal.cmd", "desktop"),
                          ("Background worker.cmd", "worker")):
            text = (ROOT / cmd).read_text()
            self.assertIn("-Component " + mode, text)
            self.assertIn("python.exe", text)  # repair check (#13)


if __name__ == "__main__":
    unittest.main()
