"""Acceptance gates. No live model, account, network or GPU is required."""
import hashlib
import json
import secrets
import shutil
import struct
import tempfile
import unittest
import zipfile
import zlib
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import app
import core
from node import envelope, harness, identity, policy, scheduler
from node.executor import Executor, Refused
from node.transport import RepoTransport
from node.wa_control import WhatsAppControl
from tools import package_release

SOURCE = Path(__file__).resolve().parents[1]


def fixture_render(args, *unused, **kwargs):
    """Fixture model boundary only. Write a valid single-pixel PNG."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data)))
    out = Path(args[args.index("-o") + 1])
    out.write_bytes(b"\x89PNG\r\n\x1a\n" +
                    chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
                    chunk(b"IDAT", zlib.compress(bytes(4))) + chunk(b"IEND", b""))


class ExecutionContract(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        shutil.copytree(SOURCE / "loras", self.root / "loras",
                        ignore=shutil.ignore_patterns("*.gguf", "*.safetensors"))
        for name in harness.WAKE_FILES:
            src = SOURCE / name
            (self.root / name).write_text(src.read_text("utf8") if name == "AGENT.md"
                                          else "# Test workspace\n", "utf8")
        self.bus = RepoTransport(self.root)
        self.actor = identity.Identity(secrets.randbits(250) + 1)
        self.policy = policy.load_policy()
        for role in ("jero", "mya"):
            self.policy["trusted_approvers"][role] = [self.actor.node_id]
        self.phone = WhatsAppControl(identity=self.actor, transport=self.bus,
                                     policy=self.policy, paired_number="10001")

    def message(self, text):
        return self.phone.handle(dict(id=secrets.token_hex(8), text=text,
                                      remoteJid="10001@s.whatsapp.net", fromMe=True))

    def proposal(self, kind, payload):
        item = envelope.make_envelope(self.actor, kind, payload)
        self.bus.put_proposal(item)
        return item

    def desktop(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.multiple(
            app, ROOT=self.root, NODE_ROOT=self.root,
            RUN=self.root / "runtime", WORK=self.root / "Studio",
            proc=None, loaded_model=None, swap_state="idle-unloaded", station=None,
            status="Ready", lastplan="", cancel=app.threading.Event()))
        app.RUN.mkdir()
        app.WORK.mkdir()
        app.station = core.Station(app, self.root / "profile")
        stack.callback(app.station.shutdown)
        stack.enter_context(patch.object(app, "binary", return_value="fixture"))
        stack.enter_context(patch.object(app, "fetch", side_effect=lambda k: k))
        stack.enter_context(patch.object(app, "free_ram", return_value=10.0))
        self.render_call = stack.enter_context(patch.object(app, "run",
                                                           side_effect=fixture_render))
        return app.Bridge()

    def test_signed_image_through_desktop_and_worker(self):
        ui = self.desktop()
        result = ui.manage(dict(cmd="add", kind="image", items=["fixture image"], gpu="0"))
        self.assertTrue(result.get("ok"), result.get("error"))
        app.station.once()
        app.station.once()
        self.assertEqual(self.render_call.call_count, 1)
        sidecars = list(app.WORK.glob("*.json"))
        self.assertEqual(len(sidecars), 1)
        side = json.loads(sidecars[0].read_text("utf8"))
        self.assertTrue(side.get("envelope_hash"), "render has no signed job reference")
        proposals = [p for p in self.bus.proposals()
                     if p["envelope_hash"] == side["envelope_hash"]]
        self.assertEqual(len(proposals), 1)
        job = proposals[0]
        self.assertTrue(envelope.verify_envelope(job)[0])
        self.assertEqual(job["job_type"], "render_batch")
        self.assertEqual(job["proposer"], app.station.identity["node_id"])
        receipts = [r for r in self.bus.results()
                    if r["envelope_hash"] == job["envelope_hash"]]
        self.assertEqual(len(receipts), 1)
        receipt = receipts[0]
        self.assertEqual(receipt["status"], "done")
        self.assertFalse(receipt["detail"].get("dry_run"))
        self.assertEqual(receipt["executor"], app.station.identity["node_id"])
        unsigned = {k: v for k, v in receipt.items() if k != "signature"}
        self.assertTrue(identity.verify(app.station.identity["public_key"],
                                        envelope.canonical(unsigned), receipt["signature"]))

    def test_owner_actions_remain_local(self):
        for kind, payload in [("publish", {}), ("spend", {}), ("destructive", {}),
                              ("dev_task", {"merge": True})]:
            with self.subTest(kind=kind):
                job = self.proposal(kind, payload)
                self.assertEqual(policy.classify(job, self.policy)[0], "jero")
                ref = job["envelope_hash"]
                for cmd in ("approve", "confirm"):
                    self.message(cmd + " " + ref[:16])
                    self.assertTrue(self.bus.decision_for(ref) is None, "remote decision persisted")

    def test_reject_survives_transport_reopen(self):
        job = self.proposal("kaggle_launch", {"topic": "fixture"})
        self.message("reject " + job["envelope_hash"][:16])
        decision = RepoTransport(self.root).decision_for(job["envelope_hash"])
        self.assertIsNotNone(decision, "no persisted rejection")
        self.assertTrue(envelope.verify_decision(decision, job)[0])
        self.assertEqual(decision["verdict"], "reject")

    def test_owner_veto_beats_auto(self):
        job = self.proposal("research", {"minutes": 5})
        veto = envelope.make_decision(self.actor, job, "reject", "jero")
        self.bus.put_decision(veto)
        executor = Executor(self.actor, self.bus, policy=self.policy)
        with self.assertRaises(Refused):
            executor.check(job, self.bus.decision_for(job["envelope_hash"]))

    def test_preview_preserves_due_work(self):
        path = self.root / "schedule.json"
        s = scheduler.Scheduler(path)
        s.add(scheduler.make_schedule("probe", "interval", {}, every_seconds=60, now=100))
        original = path.read_bytes()
        harness.run_once(self.root, self.actor, self.bus, scheduler=s, dry_run=True,
                         now=161, goal={"kind": "research", "topic": "fixture"})
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(bool(self.bus.proposals()), "preview wrote proposals")
        self.assertEqual(len(scheduler.Scheduler(path).tick(now=161)), 1)

    def test_preview_leaves_pending_and_replay_state_alone(self):
        job = self.proposal("research", {"minutes": 5})
        seen = self.root / "seen.json"
        Executor(self.actor, self.bus, seen_path=seen, dry_run=True).poll_once()
        self.assertTrue(self.bus.pending() == [job], "preview consumed proposal")
        self.assertFalse(seen.exists() and json.loads(seen.read_text("utf8")))

    def test_cancel_during_render_releases_engine(self):
        ui = self.desktop()

        def stop(*args, **kwargs):
            ui.stop()
            app.check()

        self.render_call.side_effect = stop
        reply = ui.execute(dict(action="image", prompt="fixture", gpu="0"))
        self.assertEqual(self.render_call.call_count, 1)
        self.assertIn("error", reply)
        self.assertFalse(app.GATE.locked())
        self.assertIn(app.swap_state, ("failed", "idle-unloaded"))
        self.assertFalse(list(app.WORK.glob("*.png")))

    def test_release_allows_shipped_files_only(self):
        # Synthetic adapter solely to exercise the real packaging gate.
        manifest = self.root / "loras" / "manifest.json"
        data = json.loads(manifest.read_text("utf8"))
        for item in data["loras"]:
            blob = b"fixture adapter only"
            (manifest.parent / item["files"]["gguf"]).write_bytes(blob)
            item.update(status="ready", sha256=hashlib.sha256(blob).hexdigest(),
                        size_bytes=len(blob))
        manifest.write_text(json.dumps(data), "utf8")
        shutil.copyfile(SOURCE / "app.py", self.root / "app.py")
        for name in ("Studio/session.md", "jobs/results/local.json", "runtime/temp.txt",
                     "unrelated.txt", "node-state/log.txt", "old-release.zip"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("local fixture", "utf8")
        with tempfile.TemporaryDirectory() as dest:
            out = Path(dest) / "test.zip"
            package_release.package(self.root, out)
            with zipfile.ZipFile(out) as archive:
                self.assertIn("app.py", archive.namelist())
                self.assertFalse(any(archive.read(name) == b"local fixture"
                                     for name in archive.namelist()))
