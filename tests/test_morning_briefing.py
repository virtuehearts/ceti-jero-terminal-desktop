"""Real briefing/voice queue contract, fixture synth only; never starts TTS."""
import unittest
from unittest.mock import patch

import app
from node.voice import VoiceQueue


class MorningBriefingTests(unittest.TestCase):
    def test_briefing_id_selects_exact_line_among_other_notifications(self):
        spoken = []
        queue = VoiceQueue(synthesize=lambda text: spoken.append(text) or "fixture")
        prior = queue.enqueue("An earlier system notification", kind="system")
        reply = queue.enqueue("A chat reply", kind="reply")
        state = {"briefing": ["Mya: Morning, Jero.", "Queue is clear."]}
        with patch.object(app, "VOICE", queue), patch.object(app, "command_center_state", return_value=state):
            result = app.Bridge().briefing()
            self.assertEqual(result["voice_line"]["state"], "queued")
            seq = result["voice_line"]["seq"]
            self.assertNotEqual(seq, prior["seq"])
            line, _ = queue.speak_next(kind="system", seq=seq)
            self.assertEqual(line["seq"], seq)
            self.assertEqual(spoken, ["Mya: Morning, Jero. Queue is clear."])
            self.assertEqual(queue.next_line(kind="system")["seq"], prior["seq"])
            queue.finish_current()
            self.assertEqual(queue.next_line(kind="reply")["seq"], reply["seq"])

    def test_muted_briefing_returns_muted_id_without_playback(self):
        queue = VoiceQueue(synthesize=lambda _: self.fail("Muted briefing synthesized"))
        queue.set_muted(True)
        with patch.object(app, "VOICE", queue), patch.object(
                app, "command_center_state", return_value={"briefing": ["Morning."]}):
            result = app.Bridge().briefing()
            self.assertEqual(result["voice_line"]["state"], "muted")
            self.assertTrue(result["voice"]["muted"])
            self.assertEqual(queue.speak_next(kind="system", seq=result["voice_line"]["seq"]), (None, None))

    def test_briefing_response_contains_only_sequence_and_state(self):
        queue = VoiceQueue()
        with patch.object(app, "VOICE", queue), patch.object(
                app, "command_center_state", return_value={"briefing": ["Morning."]}):
            result = app.Bridge().briefing()
            self.assertEqual(set(result["voice_line"]), {"seq", "state"})
            self.assertIsInstance(result["voice_line"]["seq"], int)
