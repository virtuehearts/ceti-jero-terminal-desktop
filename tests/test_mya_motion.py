"""Offline checks for Mya's measured anchors and audio gate."""
import json
import pathlib
import shutil
import subprocess
import unittest

from node import hud_video

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Motion(unittest.TestCase):
    def test_measured_grids(self):
        anchors = json.loads((ROOT / 'docs/mya-motion-anchors.json').read_text())
        self.assertEqual(set(anchors), set(hud_video.load(ROOT)))
        for key, entry in anchors.items():
            self.assertTrue((ROOT / entry['source']).is_file())
            w, h = entry['grid']
            self.assertEqual((w, h), (450, 720) if key.startswith('portrait/') else (256, 256))
            for x, y in entry['eyes']:
                self.assertTrue(0 < x < w and 0 < y < h)
        self.assertEqual(anchors['heads/speaking']['mouth'], [159, 138])
        self.assertEqual(anchors['portrait/explaining']['mouth'], [222, 125])

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_no_motion_from_silence(self):
        page = (ROOT / 'index.html').read_text(encoding='utf8')
        fn = page[page.index('function audioAperture'):page.index('function drawLips')]
        subprocess.run(['node', '-'], input=fn + """
const assert=require('node:assert/strict');
const audio={volume:1,readyState:4};
const w={speaking:true, analyser:{}, active:{audio},level:0};
for(const [v,n] of [[0,0],[.04,1],[.15,2],[.51,3]]){
  w.level=v; assert.equal(audioAperture(w),n);
}
for(const off of [{active:null},{speaking:false},{analyser:null},{muted:true}])
  assert.equal(audioAperture({...w,...off}),0);
for(const off of [{ended:true},{paused:true},{muted:true},{volume:0},{readyState:0}])
  assert.equal(audioAperture({...w,active:{audio:{...audio,...off}}}),0);
""", text=True, check=True, timeout=10)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_rms_gate(self):
        page = (ROOT / 'index.html').read_text(encoding='utf8')
        fn = page[page.index('function speechLevel'):page.index('function drawLips')]
        subprocess.run(['node', '-'], input=fn + """
const assert=require('node:assert/strict');
const w={level:0};
const sample=(x,t)=>w.level=speechLevel(w,x,t);
assert.equal(sample([.1,-.1],0)>.29,true);
const prior=w.level;
assert.equal(sample([.005,-.005],10),prior);
assert.equal(sample([.005],129),prior);
assert.equal(sample([.005],130),0);
assert.ok(sample([.006],150)>0);
sample([0],160);sample([.1],250);
assert.ok(sample([0],290)>0);
assert.equal(sample([0],410),0);
""", text=True, check=True, timeout=10)
