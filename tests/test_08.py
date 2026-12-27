import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from node import identity, music

ROOT = Path(__file__).resolve().parent.parent


class SynthParams(unittest.TestCase):
    def test_specs_mirror_engine(self):
        engine = (ROOT / "music/engine.js").read_text()
        self.assertEqual(len(music.PARAM_SPECS), 29)
        for name in music.PARAM_SPECS:
            self.assertIn(name + ":{", engine, name)
        for layer in music.LAYERS:
            self.assertIn(layer + ":true", engine, layer)

    def test_knob_mapping_clamps(self):
        self.assertEqual(music.clamp_param("detune", 99), 25)
        self.assertEqual(music.clamp_param("brightness", 1), 200)
        self.assertIsNone(music.clamp_param("bogus", 1))
        engine = (ROOT / "music/engine.js").read_text()
        # knobs wired to real voice/bus params, not decoration
        for token in ("params.detune", "params.brightness",
                      "params.bellRatio2", "params.reverbMix",
                      "params.echoFeedback", "params.chorusRate",
                      "params.shimmerMix", "params.sidechain",
                      "layerOn.pads", "layerOn.motif",
                      "setParam", "applyPreset", "mutate",
                      "randomize", "spectrum", "waveform"):
            self.assertIn(token, engine, token)

    def test_preset_save_load_sign(self):
        with tempfile.TemporaryDirectory() as tmp:
            ident_path = Path(tmp) / "identity.dat"
            ident_path.write_bytes((7).to_bytes(32, "big"))
            ident = identity.Identity.load(ident_path)
            path = Path(tmp) / "presets.json"
            saved = music.save_preset(path, {
                "name": "deep field", "track": 10,
                "params": {"detune": 99, "reverbMix": .8,
                           "bogus": 1},
                "layers": {"pads": True, "pulse": False,
                           "nope": True}}, identity=ident)
            self.assertEqual(saved["params"]["detune"], 25)
            self.assertNotIn("bogus", saved["params"])
            self.assertNotIn("nope", saved["layers"])
            self.assertEqual(saved["signed_by"], ident.node_id)
            self.assertTrue(identity.verify(
                ident.public_key.hex(),
                saved["preset_sha256"].encode(),
                saved["signature"]))
            loaded = music.load_presets(path)
            self.assertEqual(len(loaded), 1)
            # replace by name, unsigned stated plainly
            again = music.save_preset(path, {
                "name": "deep field", "params": {}})
            self.assertNotIn("signature", again)
            self.assertEqual(len(music.load_presets(path)), 1)

    def test_mutate_deterministic_bounded(self):
        base = music.default_params()
        a = music.mutate_params(base, seed=42)
        b = music.mutate_params(base, seed=42)
        self.assertEqual(a, b)
        self.assertEqual(a["master"], base["master"])
        for k, (lo, hi, _d) in music.PARAM_SPECS.items():
            self.assertTrue(lo <= a[k] <= hi, k)


class PresenceAndWaveform(unittest.TestCase):
    def test_portrait_assets_present(self):
        for name in ("mya-standing", "mya-explaining",
                     "mya-listening", "mya-technician",
                     "mya-terminal-avatar", "mya-portrait-concerned"):
            p = ROOT / "assets/portrait" / (name + ".webp")
            self.assertTrue(p.exists() and p.stat().st_size > 5000,
                            name)
        inv = (ROOT / "assets/INVENTORY.md").read_text()
        self.assertIn("MGPU", inv)

    def test_presence_rail_and_synth_view_in_app(self):
        html = (ROOT / "index.html").read_text()
        for token in ("presenceRail", "railAvatar", "ccPortrait",
                      "synthView", "knobGrid", "layerToggles",
                      "synthSpectrum", "presetSave", "presetExport",
                      "assets/portrait/mya-standing.webp",
                      "assets/portrait/mya-terminal-avatar.webp"):
            self.assertIn(token, html, token)
        app = (ROOT / "app.py").read_text()
        self.assertIn("musicPresetSave", app)
        self.assertIn("mya-standing.webp", app)

    def test_voice_waveform_honest_states(self):
        w = music.VoiceWaveform()
        self.assertIn("idle", w.describe())
        w.feed_level(0.5)
        self.assertIn("speaking", w.describe())
        w.set_speaking(False)
        self.assertIn("idle", w.describe())
        self.assertEqual(w.level, 0.0)
        html = (ROOT / "index.html").read_text()
        for token in ("VoiceWave", "createMediaElementSource",
                      "getByteTimeDomainData", "heroWave",
                      "railWave", "labWave", "IDLE · SILENT",
                      "real playback"):
            self.assertIn(token, html, token)
        # voice phosphor green distinct from music cyan scopes
        self.assertIn("#39ff9c", html)
        self.assertIn("#17cfff", html)


if __name__ == "__main__":
    unittest.main()
