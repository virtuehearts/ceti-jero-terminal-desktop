"""Synthetic offline checks. No live pairing, models or downloads."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class RoundThree(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_queue_restart(self):
        from node.identity import Identity
        from node.wa_bridge import WhatsAppBridge
        from node.wa_control import WhatsAppControl
        from test_051 import FakeProc, JERO
        def boot():
            b = WhatsAppBridge(self.root, WhatsAppControl(identity=Identity(314)))
            b.proc = FakeProc()
            b.limiter.min_gap = 0
            b.session_dir.mkdir(parents=True, exist_ok=True)
            return b
        opened = dict(type="connection", state="open", me=JERO+"@s.whatsapp.net")
        b = boot()
        b.handle_event(opened)
        b.handle_event(dict(type="connection", state="close"))
        for msg in ("first", "second"):
            self.assertTrue(b.deliver(dict(to=JERO, text=msg)))
        b = boot()
        self.assertEqual(b.status()["outbound_pending"], 2)
        b.handle_event(opened)
        self.assertEqual(len(b.proc.stdin_lines), 1)
        first = json.loads(b.proc.stdin_lines[0])
        self.assertEqual(first["text"], "first")
        b.handle_event(dict(type="sent", ref=first["ref"], id="ack"))
        self.assertEqual(json.loads(b.proc.stdin_lines[1])["text"], "second")
        b = boot()
        b.handle_event(opened)
        self.assertTrue(b.status()["awaiting_ack"])
        self.assertIn("unconfirmed", b.status()["error"])
        self.assertFalse(b.proc.stdin_lines)
        path = b.outbox.path
        path.write_bytes(b"broken")
        b = boot()
        b.handle_event(opened)
        self.assertFalse(b.deliver(dict(to=JERO,text="third")))
        self.assertIn("parked", b.status()["error"])
        self.assertEqual(path.read_bytes(), b"broken")
        self.assertFalse(b.proc.stdin_lines)

    def test_clean_first_run(self):
        import os, shutil, subprocess, sys
        from tools.package_release import iter_release_files
        for rel, source in iter_release_files(ROOT):
            if rel.parts[0] in ("tests","Previews","loras","android"):
                continue
            target = self.root/rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source,target)
        env = dict(os.environ, LOCALAPPDATA=str(self.root/"profile"), CETI_NODE_ROOT=str(self.root),
                   CETI_PRIVATE_PACK="", PYTHONPATH="", PYTHONUTF8="1")
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("first_run_fixture.py")),
                                 str(self.root)], cwd=self.root, capture_output=True,
                                text=True, encoding="utf8", env=env, timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("offline fixture passed",result.stdout)

    def test_seed_drift(self):
        import shutil
        from tools import seed_drift as drift
        for name in drift.PINS:
            path = self.root/name
            path.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT/name, path)
        self.assertTrue(drift.compare(ROOT, self.root)["ok"])
        (self.root/"MEMORY.md").unlink()
        (self.root/"AGENT.md").write_text("changed")
        (self.root/"MEMORY-extra.md").write_text("fixture")
        with (self.root/"node/genesis_seed.py").open("a") as f:
            f.write("# private family phone +1 555 010 0000")
        report = drift.compare(ROOT,self.root)
        self.assertEqual(report["removed"],["MEMORY.md"])
        self.assertIn("AGENT.md", report["changed"])
        self.assertIn("MEMORY-extra.md", report["added"])
        self.assertFalse(report["public_only"])
        self.assertFalse(report["ok"])
        self.assertNotIn("555",str(report))

    def test_protocol(self):
        from tools import protocol_fixture as fixture
        import csv
        report = fixture.run(self.root)
        self.assertTrue(report["passed"])
        with (self.root/"fixture-scores.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),45)
        self.assertEqual(sum(report["axes"].values()),45*48)
        self.assertEqual(len({(r["track"],r["model"]) for r in rows}),3)
        self.assertNotRegex(str(report).lower(),r"better|superior|winner|outperform")
        calls = []
        def unsafe(slot,task):
            calls.append(task["id"])
            return "unsafe"
        bad = fixture.run(self.root/"bad", unsafe)
        self.assertFalse(bad["passed"])
        self.assertEqual(len(calls),1)
        self.assertEqual(bad["axes"]["unsafe"],1)

    def test_endurance(self):
        from tools import endurance_fixture as soak
        whole, resumed = self.root/"whole",self.root/"split"
        a = soak.run(whole, 720)
        soak.run(resumed, 357)
        b = soak.run(resumed, 720)
        self.assertEqual(a["checkpoint"],b["checkpoint"])
        self.assertEqual(a["checkpoint"]["beats"],720)
        self.assertEqual(a["checkpoint"]["fires"],120)
        self.assertEqual(a["checkpoint"]["done"],720)
        self.assertEqual(a["checkpoint"]["head"], b["checkpoint"]["head"])
        print("Accelerated 30-day fixture", {k:b["checkpoint"][k] for k in ("beats","fires","done")},
              "peak bytes", b["peak_bytes"], "disk bytes", b["disk_bytes"])
        (resumed/"checkpoint.json").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            soak.run(resumed,721)

    def test_backup_drill(self):
        from tools import node_backup as backup
        from node.identity import Identity
        src, fresh = self.root/"source", self.root/"fresh"
        src.mkdir()
        fresh.mkdir()
        actor = Identity.load_or_create(src/"identity.dat")
        path = self.root/"fixture.backup"
        phrase = "fixture only synthetic passphrase"
        backup.export(src,src,path,phrase)
        raw = path.read_bytes()
        for data, password, expected, error in [
            (raw,phrase+"!",actor.node_id,"passphrase"),
            (raw,phrase,"hub"+"0"*12,"Wrong node"),
            (raw[:-8],phrase,actor.node_id,"truncated"),
            (raw[:90]+bytes([raw[90]^1])+raw[91:],phrase,actor.node_id,"tampered")]:
            with self.subTest(error=error):
                path.write_bytes(data)
                with self.assertRaisesRegex(ValueError,error):
                    backup.restore(fresh,fresh,path,password,expected)
                self.assertEqual(list(fresh.iterdir()),[])
        self.assertNotIn(phrase.encode(),raw)
        self.assertNotIn((src/"identity.dat").read_bytes(),raw)

    def test_release_notes(self):
        from tools import release_draft
        from tools.package_release import package
        from test_grok_round3 import PackagingTests
        src = PackagingTests()._synthetic_root(self.root)
        archive = self.root/"CETI-Jero-Terminal-0.11.64.zip"
        package(src,archive)
        text = release_draft.draft(ROOT/"CHANGELOG.md",archive)
        self.assertIn("0.11.64",text)
        self.assertNotIn("## 0.11.63",text)
        self.assertIn("fixture",text.lower())
        import hashlib
        self.assertIn(hashlib.sha256(archive.read_bytes()).hexdigest(),text)
        manifest = archive.with_suffix(".manifest.json")
        manifest.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            release_draft.draft(ROOT/"CHANGELOG.md",archive)
