import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from node import command_center, identity, music, whatsapp

ROOT = Path(__file__).resolve().parent.parent


class MusicManifest(unittest.TestCase):
    def test_sixteen_tracks_metadata_seeds(self):
        data = music.load_manifest()
        self.assertEqual(len(data["tracks"]), 16)
        self.assertTrue(music.verify_manifest(data))
        seeds = [t["seed"] for t in data["tracks"]]
        self.assertEqual(len(set(seeds)), 16)
        origins = [t["origin"] for t in data["tracks"]]
        self.assertEqual(origins.count("new-0.7"), 6)

    def test_engine_files_present_and_credited(self):
        engine = (ROOT / "music/engine.js").read_text()
        self.assertIn("PlantLab", engine)
        self.assertIn("S. Christian Collins",
                      engine)
        self.assertIn("window.MyaMusic", engine)
        self.assertIn("duck", engine)

    def test_sign_manifest_with_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "identity.dat"
            p.write_bytes((11).to_bytes(32, "big"))
            ident = identity.Identity.load(p)
            signed = music.sign_manifest(ident)
            self.assertEqual(signed["signed_by"], ident.node_id)
            self.assertTrue(identity.verify(
                ident.public_key.hex(),
                signed["manifest_sha256"].encode(),
                signed["signature"]))


class PlayerLogic(unittest.TestCase):
    def test_transport_and_ducking(self):
        p = music.PlayerState()
        self.assertTrue(p.config["ambience_on"])
        self.assertIn("1/16", p.play())
        self.assertIn("2/16", p.next())
        self.assertIn("1/16", p.prev())
        base = p.effective_volume
        p.duck(True)
        self.assertLess(p.effective_volume, base)
        p.duck(False)
        self.assertEqual(p.effective_volume, base)
        p.set_volume(2)
        self.assertEqual(p.volume, 1.0)
        p.set_ambience(False)
        self.assertFalse(p.playing)

    def test_commands_shared(self):
        p = music.PlayerState()
        self.assertIn("16", music.music_command(p, "tracks"))
        self.assertIn("playing", music.music_command(p, "music play 3"))
        self.assertIn("Glasshouse", music.music_command(p, "music play"))
        self.assertIn("paused", music.music_command(p, "music pause"))
        self.assertIsNone(music.music_command(p, "status"))

    def test_whatsapp_music_intents(self):
        for text in ("music next", "tracks", "music play 4"):
            intent = whatsapp.parse_intent(text)
            self.assertEqual(intent["intent"], "command", text)
        self.assertIn("music play", whatsapp.HELP_TEXT)

    def test_command_center_music_panel(self):
        panels = {p["id"]: p for p in command_center.panels({})}
        self.assertIn("music", panels)
        self.assertIn("16", " ".join(panels["music"]["lines"]))


if __name__ == "__main__":
    unittest.main()


class Presence(unittest.TestCase):
    def test_state_machine_priority(self):
        from node import presence
        self.assertEqual(presence.presence_state({})["state"], "idle")
        self.assertEqual(presence.presence_state(
            {"running": 2})["state"], "thinking")
        self.assertEqual(presence.presence_state(
            {"running": 2, "voice_speaking": True})["state"], "speaking")
        self.assertEqual(presence.presence_state(
            {"pending": 1, "voice_speaking": True})["state"], "alert")

    def test_reduced_motion_and_transparent_assets(self):
        from node import presence
        p = presence.presence_state({}, reduced_motion=True)
        self.assertFalse(p["animate"])
        for name in ("neutral", "listening", "speaking", "curious",
                     "worried", "pleased"):
            f = ROOT / f"assets/heads/mya-{name}.webp"
            self.assertTrue(f.exists(), name)
            self.assertGreater(f.stat().st_size, 1000)
        for name in ("signature_key", "cassette_archive", "bbs_inbox"):
            self.assertTrue((ROOT / f"assets/icons/{name}.webp").exists())
