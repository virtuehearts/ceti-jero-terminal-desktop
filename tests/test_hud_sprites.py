"""Generated color swatches and synthetic levels are browser fixtures only."""
import base64
import subprocess
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from node import hud_sprites as hud

ROOT = Path(__file__).resolve().parents[1]


class SpriteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "assets/sprites"
        self.folder.mkdir(parents=True)
        self.layers = {key: {"path": f"heads-neutral-{key}.png"} for key in hud.REQUIRED}
        self.item = dict(target="heads", expression="neutral", layers=self.layers,
                         anchors=dict(eyes=[.5, .25], mouth=[.5, .75]))

    def load(self):
        (self.folder / "manifest.json").write_text(json.dumps(dict(version=1, sets=[self.item])))
        return hud.load(self.root)

    def test_validation(self):
        self.assertEqual(hud.validate(self.item), "heads/neutral")
        for changes in (dict(expression="unknown"), dict(anchors=dict(eyes=[0, 2], mouth=[0, 1])),
                        dict(layers={}), dict(layers={**self.layers, "hair": {"path": "../hair.png"}})):
            with self.assertRaises(ValueError):
                hud.validate({**self.item, **changes})

    def test_fallback_and_pins(self):
        self.assertEqual(hud.load(self.root), {})
        with self.assertLogs(hud.LOG, "WARNING"):
            self.assertEqual(self.load(), {})
        for layer in self.layers.values():
            (self.folder / layer["path"]).write_bytes(b"fixture")
        layer.update(size=7, sha256=hashlib.sha256(b"fixture").hexdigest())
        self.assertIn("heads/neutral", self.load())
        for field, bad in (("size", 6), ("sha256", "0"*64)):
            old = layer[field]
            layer[field] = bad
            with self.assertLogs(hud.LOG, "WARNING"):
                self.assertEqual(self.load(), {})
            layer[field] = old

    def test_browser_fixture(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright required")
        if not shutil.which("chromium"):
            self.skipTest("Chromium required")
        if subprocess.run(["chromium", "--version"], capture_output=True).returncode:
            self.skipTest("Chromium executable unavailable")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.set_content('<img id="ccMyaHead" data-sprite="heads/neutral"><img id="ccPortrait">')
            script = (ROOT / "index.html").read_text("utf8").split("/* HUD sprites begin */")[1].split("/* HUD sprites end */")[0]
            page.add_script_tag(content=script)
            page.evaluate("""async () => {
              window.fixture = (n,size) => {
                const c=document.createElement('canvas'); c.width=c.height=size;
                const x=c.getContext('2d'); x.fillStyle='rgb('+n+',0,0)';
                x.fillRect(0,0,size,size); return c.toDataURL();
              };
              ccMyaHead.src=fixture(0,16); await ccMyaHead.decode();
            }""")
            for i, key in enumerate(sorted(self.layers), 1):
                url = page.evaluate("i=>fixture(i,4)", i)
                (self.folder / self.layers[key]["path"]).write_bytes(base64.b64decode(url.split(",")[1]))
            page.evaluate("""pack=>{
              window.voice={enabled:true, speaking:true, analyser:{},ctx:{state:'running'},level:0};
              window.sprites=installSprites(pack,()=>window.calm,()=>window.stale,voice);
              window.pixel=y=>document.querySelector('canvas').getContext('2d').getImageData(8,y,1,1).data[0];
            }""", self.load())
            page.wait_for_selector("canvas")
            for level, expected in ((0,"closed"),(.06,"small"),(.18,"open"),(.38,"wide"),
                                    (.37,"wide"),(.35,"open"),(.15,"small"),(.03,"closed")):
                got = page.evaluate("n=>{voice.level=n;sprites.paint();return pixel(12)}",level)
                self.assertEqual(got, sorted(self.layers).index("mouth-"+expected)+1)
            for key, value in (("muted", True), ("enabled", False), ("analyser", None)):
                self.assertEqual(page.evaluate("""([k,v])=>{const old=voice[k];voice.level=1;
                  voice[k]=v;sprites.paint();voice[k]=old;return pixel(12)}""",[key,value]),
                  sorted(self.layers).index("mouth-closed")+1)
            frames = page.evaluate("""()=>{
              const events=[];window.setTimeout=(f,t)=>events.push(f);
              sprites.blink();return [pixel(4),...events.map(f=>{f();return pixel(4)})];
            }""")
            self.assertEqual(frames,[sorted(self.layers).index("eyes-"+k)+1
                                     for k in ("half","closed","half","open")])
            for flag in ("calm","stale"):
                self.assertTrue(page.evaluate("""k=>{window[k]=true;sprites.paint();window[k]=false;
                  return !document.querySelector('canvas') && !ccMyaHead.style.display}""", flag))
            browser.close()

    @unittest.skipUnless(shutil.which("node"), "Node required for DOM fixture")
    def test_layer_selection_dom_fixture(self):
        source = (ROOT / "index.html").read_text("utf8")
        script = source.split("/* HUD sprites begin */")[1].split("/* HUD sprites end */")[0]
        fixture = """
const assert = require('node:assert/strict');
const frames = [], timers = [];
const base = {complete:true, naturalWidth:100, naturalHeight:80,
  style:{setProperty(){}}, dataset:{sprite:'heads/neutral'},
  after(c){c.isConnected=true}, addEventListener(){}};
const canvas = {setAttribute(){},remove(){this.isConnected=false},
  getContext(){return {clearRect(){frames.length=0},drawImage(img){frames.push(img.src)}}}};
const document = {getElementById:id=>id==='ccMyaHead'?base:{...base,dataset:{}},
  createElement:()=>({...canvas}), addEventListener(){}};
class Image {async decode(){}}
const setTimeout=(fn,ms)=>timers.push(fn);
const voice={enabled:true, speaking:true, analyser:{},ctx:{state:'running'},level:0};
let calm=false,stale=false;
assert.equal(installSprites({}), null);
const images=Object.fromEntries(LAYERS.map(k=>[k,k]));
const pack={'heads/neutral':{images,anchors:{eyes:[.5,.25],mouth:[.5,.75]}}};
const hud=installSprites(pack,()=>calm,()=>stale,voice);
setImmediate(()=>{
  assert.equal(frames[1],'eyes-open');
  for(const [v,k] of [[0,0],[.06,1],[.18,2],[.38,3],[.37,3],[.35,2],[.15,1],[.03,0]]) {
    voice.level=v; hud.paint();
    assert.equal(frames[2],'mouth-'+['closed','small','open','wide'][k]);
  }
  voice.level=1;
  for(const [k,v] of [['enabled',false],['muted',true],['analyser',null]]) {
    const old=voice[k];voice[k]=v;hud.paint();assert.equal(frames[2],'mouth-closed');voice[k]=old;
  }
  hud.blink();assert.equal(frames[1],'eyes-half');
  for(const k of ['closed','half','open']) {timers.shift()();assert.equal(frames[1],'eyes-'+k)}
  for(const pair of [[true,false],[false,true]]) {
    [calm,stale]=pair; frames.length=0; hud.blink();hud.paint();assert.equal(frames.length,0);
  }
});
"""
        subprocess.run(["node", "-"], input=script+fixture.replace("LAYERS",json.dumps(sorted(hud.REQUIRED))),
                       text=True, check=True, timeout=10)
