"""Emotion video pack: loader validation + JS state machine fixture.

Loader fixtures are container-magic only; the shipped 16-loop pack is
verified against its pinned manifest separately.
"""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from node import hud_video as vid

ROOT = Path(__file__).resolve().parents[1]
WEBM = b"\x1a\x45\xdf\xa3" + b"fixture"
MP4 = b"\x00\x00\x00\x18ftypisom" + b"fixture"


class VideoLoaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "assets/video"
        self.folder.mkdir(parents=True)
        self.item = dict(
            target="portrait", expression="standing",
            clips={kind: {"path": f"portrait-standing-{kind}.webm"}
                   for kind in ("enter", "loop", "exit")})

    def write(self, item=None):
        for spec in (item or self.item)["clips"].values():
            raw = MP4 if spec["path"].endswith(".mp4") else WEBM
            (self.folder / spec["path"]).write_bytes(raw)
        (self.folder / "manifest.json").write_text(
            json.dumps(dict(version=1, sets=[item or self.item])))

    def test_validation(self):
        self.assertEqual(vid.validate(self.item), "portrait/standing")
        loop_only = dict(self.item, clips={"loop": self.item["clips"]["loop"]})
        self.assertEqual(vid.validate(loop_only), "portrait/standing")
        for bad in (
                dict(self.item, expression="unknown"),
                dict(self.item, target="heads"),  # standing is portrait-only
                dict(self.item, clips={"enter": self.item["clips"]["enter"]}),
                dict(self.item, clips={"loop": {"path": "../loop.webm"}}),
                dict(self.item, clips={"loop": {
                    "path": "portrait-standing-loop.mov"}}),
                dict(self.item, clips={"loop": {
                    "path": "portrait-standing-loop.webm",
                    "size": vid.LIMITS["loop"] + 1}}),
                dict(self.item, clips={"loop": {
                    "path": "portrait-standing-loop.webm", "sha256": "XYZ"}}),
                dict(self.item, extra=True)):
            with self.assertRaises(ValueError):
                vid.validate(bad)

    def test_load_and_fallback(self):
        self.assertEqual(vid.load(self.root), {})  # absent dir: static
        with self.assertLogs(vid.LOG, "WARNING"):
            self.assertEqual(vid.load(self.root), {})  # manifest missing
        self.write()
        pack = vid.load(self.root)
        clips = pack["portrait/standing"]["clips"]
        self.assertEqual(set(clips), {"enter", "loop", "exit"})
        self.assertTrue(all(v.startswith("data:video/webm;base64,")
                            for v in clips.values()))

    def test_pins_magic_and_mp4(self):
        item = dict(self.item, clips={"loop": {
            "path": "portrait-standing-loop.mp4", "size": len(MP4),
            "sha256": hashlib.sha256(MP4).hexdigest()}})
        self.write(item)
        pack = vid.load(self.root)
        self.assertTrue(pack["portrait/standing"]["clips"]["loop"]
                        .startswith("data:video/mp4;base64,"))
        for field, bad in (("size", 3), ("sha256", "0" * 64)):
            item["clips"]["loop"][field] = bad
            self.write(item)
            with self.assertLogs(vid.LOG, "WARNING"):
                self.assertEqual(vid.load(self.root), {})
        # Wrong container magic rejects the affected set.
        item["clips"]["loop"] = {"path": "portrait-standing-loop.webm"}
        self.write(item)
        (self.folder / "portrait-standing-loop.webm").write_bytes(b"notwebm!")
        with self.assertLogs(vid.LOG, "WARNING"):
            self.assertEqual(vid.load(self.root), {})

    def test_oversize_and_symlink_rejected(self):
        self.write()
        big = self.folder / "portrait-standing-loop.webm"
        with big.open("wb") as fh:
            fh.write(WEBM)
            fh.truncate(vid.LIMITS["loop"] + 1)
        with self.assertLogs(vid.LOG, "WARNING"):
            self.assertEqual(vid.load(self.root), {})
        self.write()
        target = self.folder / "portrait-standing-enter.webm"
        target.unlink()
        try:
            target.symlink_to(self.folder / "portrait-standing-loop.webm")
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertLogs(vid.LOG, "WARNING"):
            self.assertEqual(vid.load(self.root), {})

    def test_missing_set_isolated(self):
        self.write()
        missing = dict(target="heads", expression="neutral",
                       clips={"loop": {"path": "heads-neutral-loop.webm"}})
        (self.folder / "manifest.json").write_text(json.dumps(
            dict(version=1, sets=[missing, self.item])))
        with self.assertLogs(vid.LOG, "WARNING"):
            self.assertEqual(set(vid.load(self.root)), {"portrait/standing"})

    def test_page_budget_and_single_embedding(self):
        import app
        from unittest.mock import patch
        pack = vid.load(ROOT)
        page = app.html()
        self.assertLess(len(page.encode()), 3_400_000)
        for item in pack.values():
            for uri in item["clips"].values():
                self.assertEqual(page.count(uri), 1)
        pack["portrait/listening"] = pack["portrait/standing"]
        with patch.object(vid, "load", return_value=pack):
            self.assertEqual(app.html().count(pack["portrait/standing"]["clips"]["loop"]), 1)

    def test_no_orphans(self):
        folder = ROOT / "assets/video"
        sets = json.loads((folder / "manifest.json").read_text("utf8"))["sets"]
        self.assertEqual({spec["path"] for item in sets for spec in item["clips"].values()},
                         {p.name for p in folder.iterdir() if p.suffix.lower().lstrip(".") in vid.MIME})
        self.assertEqual(len(vid.load(ROOT)), len(sets))

    def test_shipped_pack_sixteen_loops(self):
        pack = vid.load(ROOT)
        self.assertEqual(set(pack), {
            "portrait/standing", "portrait/listening",
            "portrait/portrait-concerned", "portrait/explaining",
            "heads/neutral", "heads/listening",
            "heads/worried", "heads/speaking",
            "portrait/checking", "portrait/parked", "portrait/error",
            "portrait/alert", "portrait/empty", "portrait/offline",
            "heads/curious", "heads/pleased"})
        for key, item in pack.items():
            self.assertEqual(set(item["clips"]), {"loop"}, key)
            self.assertTrue(item["clips"]["loop"].startswith(
                "data:video/webm;base64,"), key)
        # Relative root must load too (resolved-parent regression).
        import os
        cwd = os.getcwd()
        try:
            os.chdir(ROOT)
            self.assertEqual(set(vid.load(Path("."))), set(pack))
        finally:
            os.chdir(cwd)

    def test_release_zip_excludes_local_packs(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "package_release", ROOT / "tools/package_release.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        video_files = mod._video_files(ROOT)
        for rel in ("assets/video/manifest.json",
                    "assets/video/portrait-standing-loop.webm",
                    "assets/video/heads-worried-loop.webm"):
            self.assertTrue(mod._allowed(Path(rel), (), video_files), rel)
        for rel in ("assets/video/undeclared-loop.webm",
                    "assets/sprites/manifest.json"):
            self.assertFalse(mod._allowed(Path(rel), (), video_files), rel)
        self.assertTrue(mod._allowed(
            Path("assets/portrait/mya-standing.webp"), ()))


    def test_state_contract(self):
        from node.presence import STATES
        page = (ROOT / "index.html").read_text("utf8")
        poses = json.loads(page.split("const HUD_POSES = ")[1].split(";")[0])
        self.assertEqual(set(poses), set(STATES))
        pack = vid.load(ROOT)
        for state, (loop, still, head, label) in poses.items():
            self.assertIn("portrait/" + loop, pack)
            self.assertIn("heads/" + head, pack)
            self.assertIn(still, ("standing", "listening", "technician", "explaining"))
            self.assertTrue(label)
        self.assertEqual(poses["listening"][:3], ["listening", "listening", "listening"])

    def test_presence_matrix_assets_and_badge(self):
        source = (ROOT / "index.html").read_text("utf8")
        for state in ("idle", "thinking", "checking", "parked",
                      "speaking", "alert", "offline", "error",
                      "empty_queue"):
            self.assertIn(f'"{state}"', source, state)
        # Every per-state static asset is a full literal path (so
        # app.html inlines it) and exists on disk: no broken stage.
        import re
        paths = set(re.findall(
            r'"(assets/(?:heads|portrait)/mya-[a-z-]+\.webp)"', source))
        self.assertGreaterEqual(len(paths), 9)
        for rel in paths:
            self.assertTrue((ROOT / rel).is_file(), rel)
        for badge in ('id="railAudio"', 'id="heroAudio"',
                      "SILENT / FLAT", "TTS LIVE"):
            self.assertIn(badge, source, badge)
        # No ghosting: static crossfades out and stays hidden
        # under an opaque loop (360x640 clip vs 450x720 static
        # padding otherwise shows a second tiara/hair/arms), and
        # the loop is scaled to the static character box.
        self.assertIn("#ccPortraitStage.clip-ready > img", source)
        self.assertIn("opacity:0; visibility:hidden", source)
        self.assertIn("transform:scale(1.106)", source)
        self.assertIn("transform:scale(.983)", source)
        expected = {
            "idle": ["standing","standing","neutral","idle · neutral"],
            "thinking": ["listening","listening","listening","thinking · listening"],
            "checking": ["checking","technician","curious","checking · curious"],
            "speaking": ["explaining","explaining","speaking","speaking · explaining"],
            "listening": ["listening","listening","listening","listening"],
            "parked": ["parked","listening","worried","parked · worried"],
            "error": ["error","listening","worried","error · worried"],
            "alert": ["alert","listening","worried","alert · worried"],
            "empty_queue": ["empty","standing","pleased","queue empty · pleased"],
            "offline": ["offline","standing","neutral","offline · neutral"],
        }
        actual = json.loads(source.split("const HUD_POSES = ")[1].split(";")[0])
        for state, row in expected.items():
            self.assertEqual(actual[state], row, state)
        # Dialogue delta: canvas scene, hash-keyed typewriter fed by
        # real briefing, helper chips as choices, no fixture lines,
        # no home-approve choice path.
        for token in ('id="presenceScene"', 'id="vnBox"', 'id="vnHead"',
                      "__vnSetLine", "vnHash", 'data-mode="standing"',
                      'class="vn-choices" id="morningHelper"'):
            self.assertIn(token, source, token)
        self.assertNotIn("I made zero calls", source)
        self.assertIn('id="railPortraitLabel"', source)
        # New literal assets are inlined for the desktop window.
        app_source = (ROOT / "app.py").read_text("utf8")
        self.assertIn('"assets/heads/mya-pleased.webp"', app_source)
        self.assertIn(
            '"assets/portrait/mya-portrait-neutral.webp"', app_source)
        # No Neon reference-sheet assets wired into the live HUD.
        self.assertNotIn("matrix-9state", source)
        self.assertNotIn("hud-1366x768-ref", source)

    @unittest.skipUnless(shutil.which("node"), "Node required for DOM fixture")
    def test_state_machine_dom_fixture(self):
        source = (ROOT / "index.html").read_text("utf8")
        script = source.split("/* HUD video begin */")[1] \
            .split("/* HUD video end */")[0]
        fixture = r"""
const assert = require('node:assert/strict');
const wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
class FakeVideo {
  constructor(){ this.dataset={}; this.listeners={}; this.src='';
    this.loop=false; this.paused=true; this.failPlay=false;
    const classes=new Set();
    this.classList={toggle:(c,on)=>on?classes.add(c):classes.delete(c),
      contains:c=>classes.has(c), add:c=>classes.add(c),
      remove:c=>classes.delete(c)}; }
  setAttribute(){} removeAttribute(n){ if(n==='src') this.src=''; }
  load(){} pause(){ this.paused=true; }
  play(){ if(this.failPlay) return Promise.reject(Error('nope'));
    this.paused=false; this.fire('canplay'); return Promise.resolve(); }
  addEventListener(n,f){ (this.listeners[n] ||= []).push(f); }
  fire(n){ (this.listeners[n]||[]).forEach(f=>f()); }
}
const image={dataset:{sprite:'portrait/standing'}};
const stage={children:[], dataset:{}, append(v){ this.children.push(v); }};
const doc={hidden:false, body:{dataset:{}},
  getElementById:id=>id==='ccPortrait'?image:stage,
  createElement:()=>new FakeVideo(), addEventListener(){}};
const pack={
 'portrait/standing':{clips:{enter:'data:,s-enter',loop:'data:,s-loop',exit:'data:,s-exit'}},
 'portrait/explaining':{clips:{loop:'data:,e-loop'}},
 'portrait/listening':{clips:{enter:'data:,l-enter',loop:'data:,l-loop'}},
 'portrait/checking':{clips:{loop:'data:,c-loop'}},
 'portrait/parked':{clips:{loop:'data:,p-loop'}},
 'portrait/offline':{clips:{loop:'data:,o-loop'}},
 'portrait/error':{clips:{loop:'data:,err-loop'}},
 'portrait/empty':{clips:{loop:'data:,empty-loop'}},
 'portrait/alert':{clips:{loop:'data:,a-loop'}}};
let calm=false, stale=false;
assert.equal(installEmotionVideo(null,()=>calm,()=>stale,null,doc), null);
assert.equal(installEmotionVideo({},()=>calm,()=>stale,null,doc), null);
const hud=installEmotionVideo(pack,()=>calm,()=>stale,null,doc);
const v=hud.video;
assert.equal(v.muted,true); assert.equal(v.playsInline,true);
assert.equal(v.autoplay,true);
const warnings=[];
console.warn=(...msg)=>warnings.push(msg.join(' '));
// enter -> loop, static underneath until canplay fades video in
hud.setState('idle');
assert.deepEqual([hud.state().phase, v.src, hud.state().on],
                 ['enter','data:,s-enter',true]);
v.fire('ended');
assert.deepEqual([hud.state().phase, v.src, v.loop],
                 ['loop','data:,s-loop',true]);
// leave: exit plays, then synthetic enter over static, then loop
hud.setState('speaking');
assert.deepEqual([hud.state().phase, v.src], ['exit','data:,s-exit']);
v.fire('ended');
assert.deepEqual([hud.state().active, hud.state().phase, v.src],
                 ['portrait/explaining','enter','data:,e-loop']);
await wait(300); assert.equal(hud.state().phase,'loop');
// no exit clip on explaining: synthetic exit fade, then enter
hud.setState('thinking');
assert.equal(hud.state().phase,'exit');
await wait(320);
assert.deepEqual([hud.state().phase, v.src], ['enter','data:,l-enter']);
v.fire('ended'); assert.equal(hud.state().phase,'loop');
// checking/parked/offline/error/empty/alert each animate own loop
for (const [st,key] of [['checking','portrait/checking'],
    ['parked','portrait/parked'],['offline','portrait/offline'],
    ['error','portrait/error'],['empty_queue','portrait/empty'],
    ['alert','portrait/alert']]) {
  hud.setState(st); await wait(620);
  assert.deepEqual([hud.state().active, hud.state().phase],
                   [key,'loop'], st);
}
// unknown state: static fallback, video off
hud.setState('bogus'); await wait(320);
assert.deepEqual([hud.state().phase, hud.state().on,
                  doc.body.dataset.emotionVideo], ['static',false,'0']);
// reduced motion / stale / hidden each force static
hud.setState('idle'); v.fire('ended'); assert.equal(hud.state().phase,'loop');
calm=true; hud.paint(); assert.equal(hud.state().phase,'static');
calm=false; hud.paint(); assert.equal(hud.state().phase,'enter');
v.fire('ended'); stale=true; hud.paint();
assert.equal(hud.state().phase,'static');
stale=false; hud.paint(); v.fire('ended');
doc.hidden=true; hud.paint(); assert.equal(hud.state().phase,'static');
doc.hidden=false;
// decode error on loop disables the set, no retry flicker
hud.paint(); v.fire('ended'); assert.equal(hud.state().phase,'loop');
v.fire('error'); assert.equal(hud.state().phase,'static');
hud.paint(); assert.equal(hud.state().phase,'static');
v.fire('error'); hud.setState('idle');
assert.equal(warnings.length,1);
assert.ok(warnings[0].includes("portrait/standing"));
assert.equal(hud.state().phase, 'static');
// head instance: same machine, heads target + state map
const headImage={dataset:{sprite:'heads/neutral'}};
const headStage={children:[], dataset:{}, append(v){ this.children.push(v); }};
const headDoc={hidden:false, body:{dataset:{}},
  getElementById:id=>id==='ccMyaHead'?headImage:headStage,
  createElement:()=>new FakeVideo(), addEventListener(){}};
const headPack={'heads/neutral':{clips:{loop:'data:,h-neutral'}},
  'heads/listening':{clips:{loop:'data:,h-listening'}},
  'heads/worried':{clips:{loop:'data:,h-worried'}},
  'heads/speaking':{clips:{loop:'data:,h-speaking'}}};
const head=installEmotionVideo(headPack,()=>false,()=>false,null,headDoc,
  {image:'ccMyaHead', stage:'ccHeadStage', target:'heads',
   fallback:'heads/neutral',
   states:{idle:'neutral', speaking:'speaking',
           thinking:'listening', alert:'worried'}});
head.setState('thinking');
assert.deepEqual([head.state().active, head.state().phase, head.video.src],
                 ['heads/listening','enter','data:,h-listening']);
await wait(300); assert.equal(head.state().phase,'loop');
head.setState('alert');
assert.equal(head.state().phase,'exit'); await wait(320);
assert.deepEqual([head.state().active, head.video.src],
                 ['heads/worried','data:,h-worried']);
await wait(300); assert.equal(head.state().phase,'loop');
head.setState('parked');
assert.equal(head.state().phase,'exit'); await wait(320);
assert.equal(head.state().phase,'static');
})().catch(e => { console.error(e); process.exit(1); });
"""
        subprocess.run(["node", "-"], input=script + fixture, text=True,
                       check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
