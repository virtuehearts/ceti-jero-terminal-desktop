"""0.4.1 correction: Mya desktop system, voice always on, identity."""

import tempfile
import unittest
from pathlib import Path

from node import console, projects
from node.identity import Identity, identity_status
from node.voice import DEFAULT_CONFIG, VoiceQueue

ROOT = Path(__file__).resolve().parent.parent
STATE = {"node_id": "hubabc123def456", "display_name": "laptop",
         "fingerprint": "HUB-AAAA-BBBB-CCCC-DDDD", "queued": 0,
         "pending": 0, "ledger_height": 3, "ledger_state": "OK",
         "identity_status": "present", "voice_on": True,
         "projects": projects.list_projects()}


class VoiceTests(unittest.TestCase):
    def test_always_on_by_default_and_order(self):
        self.assertTrue(DEFAULT_CONFIG["tts_always_on"])
        spoken = []
        q = VoiceQueue(synthesize=lambda t: spoken.append(t) or "wav")
        q.enqueue("first reply", kind="reply")
        q.notify("job_done", "render finished")
        line, audio = q.speak_next()
        self.assertEqual((line["text"], audio), ("first reply", "wav"))
        line, _ = q.speak_next()
        self.assertEqual(line["kind"], "job")
        self.assertEqual(spoken, ["first reply", "render finished"])
        self.assertFalse(q.status()["speaking"])

    def test_mute_records_but_never_synthesizes(self):
        q = VoiceQueue(synthesize=lambda t: "wav")
        q.set_muted(True)
        line = q.enqueue("quiet line")
        self.assertEqual(line["state"], "muted")
        self.assertEqual(q.speak_next(), (None, None))
        q.set_muted(False)
        q.enqueue("audible")
        self.assertEqual(q.speak_next()[0]["text"], "audible")

    def test_interrupt_drops_chatter_keeps_urgent(self):
        q = VoiceQueue(synthesize=lambda t: "wav")
        q.enqueue("speaking now")
        q.next_line()
        q.enqueue("chatter", kind="reply")
        q.notify("approval_needed", "Kaggle job needs a decision")
        self.assertEqual(q.interrupt(), 1)
        line, _ = q.speak_next()
        self.assertEqual(line["kind"], "approval")

    def test_volume_clamped_and_unwired_refused(self):
        q = VoiceQueue()
        self.assertEqual(q.set_volume(2.5), 1.0)
        self.assertEqual(q.set_volume(-1), 0.0)
        q.enqueue("hello")
        with self.assertRaises(RuntimeError):
            q.speak_next()


class IdentitySurfacingTests(unittest.TestCase):
    def test_missing_invalid_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "identity.dat"
            missing = identity_status(path)
            self.assertEqual(missing["status"], "missing")
            self.assertIsNone(missing["node_id"])
            path.write_bytes(b"short")
            self.assertEqual(identity_status(path)["status"], "invalid")
            path.unlink()
            ident = Identity.load_or_create(path)
            present = identity_status(path)
            self.assertEqual(present["status"], "present")
            self.assertEqual(present["node_id"], ident.node_id)
            self.assertEqual(present["fingerprint"], ident.fingerprint)


class FramingTests(unittest.TestCase):
    def test_console_nothing_simulated(self):
        page = console.page("t", "LAPTOP // TERMINAL READY", STATE)
        for banned in ("MOCK HARDWARE", "LOCAL FICTION", "simulated"):
            self.assertNotIn(banned, page)
        for marker in ("MYA // DESKTOP SYSTEM", "VOX",
                       "hubabc123def456", "voice always on"):
            self.assertIn(marker, page)

    def test_missing_identity_stated_plainly(self):
        state = dict(STATE, identity_status="missing", node_id="")
        page = console.page("t", "LAPTOP // TERMINAL READY", state)
        self.assertIn("No node identity yet", page)

    def test_persona_is_mya_not_khan(self):
        persona = (ROOT / "persona.md").read_text()
        self.assertIn("You are Mya", persona)
        self.assertIn("Khan is CETI's brain persona", persona)
        self.assertNotIn("manner of\nKhan", persona)
        agent = (ROOT / "AGENT.md").read_text()
        self.assertNotIn("node voice for tone", agent)
        self.assertIn("tts_always_on", agent)

    def test_projects_game_is_work_not_app(self):
        page = projects.render_projects_page(STATE)
        self.assertIn("JERO TERMINAL // PROJECT", page)
        self.assertIn("desktop system is Mya", page)
        self.assertNotIn("MOCK", page)


if __name__ == "__main__":
    unittest.main()
