"""Offline synthetic fixtures only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


class Polish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_verdict(self):
        from test_receipt_triage import receipt_set, write
        from tools import laptop_verdict as v, planner_spotcheck as spot
        def held():
            ok, text = v.verdict(self.root)
            self.assertFalse(ok)
            self.assertIn("completed=0", text)
            return text
        self.assertIn("missing native.json", held())
        receipt_set(self.root)
        data = spot.run()
        path = self.root/"spotcheck.json"
        write(path, data)
        self.assertIn("fixture", held())
        data["mode"] = "real"
        write(path, data)
        self.assertIn("invalid spotcheck", held())
        receipt = self.root/"quality.json"
        row = json.loads(receipt.read_text())
        row["mode"] = "real"
        write(receipt, row)
        held()
        receipt.write_text("{}")
        self.assertIn("checksum mismatch", held())

    def install(self, folder):
        from node.identity import Identity
        from node.ledger import Ledger
        folder.mkdir()
        actor = Identity.load_or_create(folder/"identity.dat")
        Ledger(folder/"node-state/ledger.jsonl").append("fixture", "a"*64, {}, now=1)
        for name, body in {"node/policy.json": json.dumps({"trusted_approvers":{"jero":[actor.node_id]}}),
                           "runtime/desktop.json": '{"mode":"fixture"}',
                           "node-state/schedules.json": "[]"}.items():
            path = folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body)
        return actor

    def test_upgrade(self):
        from tools.upgrade_install import upgrade
        old, new = self.root/"old", self.root/"next"
        self.install(old)
        self.install(new)
        for folder, version in ((old, "0.11.63"), (new, "0.11.64")):
            (folder/"README.md").write_text("Latest packaged release: v"+version)
            (folder/"app.py").write_text(version)
        def snapshot():
            return {p.relative_to(old):p.read_bytes() for p in old.rglob("*") if p.is_file()}
        before = snapshot()
        def fail(stage):
            (stage/"identity.dat").write_bytes(b"damaged")
            raise RuntimeError("startup failed")
        with self.assertRaisesRegex(RuntimeError, "parked"):
            upgrade(old, new, fail)
        self.assertEqual(snapshot(), before)
        upgrade(old, new, lambda stage: (stage/"app.py").read_text()=="0.11.64")
        after = snapshot()
        for name in before:
            if name.name not in ("README.md", "app.py"):
                self.assertEqual(before[name], after[name])
        (new/"README.md").write_text("Latest packaged release: v0.11.63")
        with self.assertRaisesRegex(ValueError, "downgrade"):
            upgrade(old, new, Mock())

    def test_backup(self):
        from tools.node_backup import export, restore
        from node.identity import Identity
        src, dst, archive = (self.root/n for n in ("src","fresh","backup"))
        actor = self.install(src)
        from node.recovery import claim, ReviewRequired
        job = dict(proposer=actor.node_id, nonce="c"*32, envelope_hash="a"*64)
        claim(src, job)
        (src/"node-state/whatsapp.json").write_text("fixture-session")
        (src/"runtime/vault.json").write_text("fixture-credential")
        phrase = "offline fixture passphrase"
        export(src, src, archive, phrase)
        raw = archive.read_bytes()
        for value in [b"fixture-session", b"fixture-credential", b"identity.dat",
                      (src/"identity.dat").read_bytes(), phrase.encode()]:
            self.assertNotIn(value, raw)
        dst.mkdir()
        for node, data in [("other", raw), (actor.node_id, raw[:-1]+bytes([raw[-1]^1]))]:
            archive.write_bytes(data)
            with self.assertRaises(ValueError):
                restore(dst, dst, archive, phrase, node)
            self.assertEqual(list(dst.iterdir()), [])
        archive.write_bytes(raw)
        restore(dst, dst, archive, phrase, actor.node_id)
        self.assertEqual(Identity.load(dst/"identity.dat").node_id, actor.node_id)
        for name in ("node-state/ledger.jsonl","node-state/schedules.json","node/policy.json"):
            self.assertEqual((dst/name).read_bytes(), (src/name).read_bytes())
        self.assertFalse((dst/"node-state/whatsapp.json").exists())
        with self.assertRaises(ReviewRequired):
            claim(dst, job)
        (src/"node-state/schedules.json").write_text('[{"password":"fixture"}]')
        with self.assertRaises(ValueError):
            export(src, src, self.root/"unsafe", phrase)

    def test_toronto_clock(self):
        from datetime import datetime
        from node.scheduler import make_schedule, Scheduler, next_run_after
        def epoch(s):
            return int(datetime.fromisoformat("2027-"+s).timestamp())
        for kind in ("daily","weekly"):
            for day, wall, utc in (("03-14","02:30","07:30"),("11-07","01:30","05:30")):
                path = self.root/(kind+day)
                scheduler = Scheduler(path)
                fire = epoch(day+"T"+utc+"+00:00")
                spec = make_schedule("fixture", kind, {}, time_hhmm=wall, dow=6, now=fire-7200)
                self.assertEqual(spec["next_run"], fire)
                scheduler.add(spec)
                self.assertEqual(len(scheduler.tick(fire)), 1)
                for tick in (fire-1800, fire, fire+3600):
                    self.assertEqual(Scheduler(path).tick(tick), [])
                late = fire+22*86400
                self.assertEqual(len(Scheduler(path).tick(late)), 1)
                self.assertFalse(Scheduler(path).tick(late))
                if day=="11-07":
                    self.assertGreater(next_run_after(spec, fire+2000), fire+3600)

    def test_signed_fuzz(self):
        from node import envelope as e
        from node.identity import Identity
        from node.transport import RepoTransport
        from node.dispatch import SignedDispatch, DispatchRefused
        actor = Identity(211)
        dispatch = SignedDispatch(actor, RepoTransport(self.root))
        def build(owner):
            return e.make_envelope(owner, "research", {"topic":"fixture"},
                                   cost={"minutes":1}, now=1000, ttl_seconds=60)
        def invoke(job, handler, now=1001):
            return dispatch.run("research", {}, {}, handler, envelope=job, now=now)
        bad = Mock(return_value={})
        good = build(actor)
        for job, now in [(good, 1061), (dict(good, payload={"topic":"edited"}),1001),
                         (build(Identity(212)), 1001)]:
            with self.subTest(now=now), self.assertRaises(DispatchRefused):
                invoke(job, bad, now)
        for field,value in [("apiKey","fixture"), ("accessToken","fixture"),
                            ("privateKey","fixture"), ("note","Bearer "+"z"*24),
                            ("note","ghp_"+"x"*36), ("note","sk-"+"y"*32),
                            ("note","-----BEGIN PRIVATE KEY-----")]:
            job = build(actor)
            job["payload"] = {"nested":[{field:value}]}
            job["payload_hash"] = e.sha256_hex(job["payload"])
            job["envelope_hash"] = e.envelope_hash(job)
            job["signature"] = actor.sign(e.canonical(e._unsigned(job)))
            with self.subTest(field=field), self.assertRaises(DispatchRefused):
                invoke(job, bad)
        handler = Mock(return_value={})
        invoke(good, handler)
        with self.assertRaises(DispatchRefused):
            invoke(good, bad)
        handler.assert_called_once()
        bad.assert_not_called()

    def test_baileys_disconnect(self):
        from test_051 import FakeProc, JERO, event
        from node import envelope, policy
        from node.identity import Identity
        from node.transport import RepoTransport
        from node.wa_bridge import WhatsAppBridge
        from node.wa_control import WhatsAppControl
        actor = Identity(213)
        bus = RepoTransport(self.root)
        rules = policy.load_policy()
        rules["trusted_approvers"]["jero"] = [actor.node_id]
        bridge = WhatsAppBridge(self.root, WhatsAppControl(actor, bus, rules))
        bridge.proc = FakeProc()
        bridge.limiter.min_gap = 0
        opened = dict(type="connection", state="open", me=JERO+"@s.whatsapp.net")
        bridge.handle_event(opened)
        bridge.handle_event(dict(type="connection", state="close"))
        for text in ("first","second"):
            bridge.deliver(dict(to=JERO,text=text))
        self.assertFalse(bridge.proc.stdin_lines)
        bridge.handle_event(opened)
        for i,text in enumerate(("first","second")):
            self.assertEqual(len(bridge.proc.stdin_lines),i+1)
            cmd = json.loads(bridge.proc.stdin_lines[i])
            self.assertEqual(cmd["text"],text)
            bridge.handle_event(dict(type="sent", id=str(i), ref=cmd["ref"]))
        self.assertEqual(bridge.status()["outbound_pending"],0)
        job = envelope.make_envelope(actor,"publish",{"target":"fixture"})
        bus.put_proposal(job)
        bridge.handle_event(event("approve "+job["envelope_hash"][:16]))
        self.assertFalse(bus.decisions())
        bridge.handle_event({"type":"logged_out"})
        self.assertEqual(bridge.status()["state"], "not_paired")
        self.assertIn("expired", bridge.status()["error"])

    def test_package(self):
        from test_grok_round3 import PackagingTests
        from tools import package_release as pkg
        root = PackagingTests()._synthetic_root(self.root)
        zips = []
        for n in ("one", "two"):
            out = self.root/n/"fixture.zip"
            pkg.package(root, out)
            zips.append(out.read_bytes())
            files = pkg.package_check(out)
            self.assertIn("app.py",files)
            for name in files:
                self.assertFalse(any(part in name for part in ("identity.dat","session","credential")))
            for target in (out.parent/"SHA256SUMS", out.with_suffix(".manifest.json"), out):
                saved = target.read_bytes()
                target.write_bytes(saved+b"corrupt")
                with self.assertRaises(ValueError):
                    pkg.package_check(out)
                target.write_bytes(saved)
        self.assertEqual(*zips)

    def test_page_budget(self):
        from tools import startup_budget as budget
        import subprocess, sys
        with self.assertRaisesRegex(ValueError, "headroom"):
            budget.check("x"*(budget.BASELINE+1))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            budget.check("data:image/webp;base64,YWJj "*2)
        process = subprocess.run([sys.executable, "-m", "tools.startup_budget"],
                                 cwd=Path(__file__).resolve().parents[1],
                                 capture_output=True, text=True, check=True, timeout=60)
        result = json.loads(process.stdout)
        print("Cold desktop HTML fixture", result)
        self.assertGreater(result["cold_ms"], 0)
        self.assertGreaterEqual(result["headroom"], 261644)
