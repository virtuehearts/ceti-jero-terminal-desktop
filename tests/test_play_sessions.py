import unittest
from node.speech import Resident


class Sessions(unittest.TestCase):
    def test_replay_ignores_late_end(self):
        s = Resident([])
        for clip, play in [('a', 'one'), ('b', 'two'), ('a', 'three')]:
            s.ack(clip, 'playing', play)
        s.ack('a', 'ended', 'one')
        s.ack('b', 'pause', 'two')
        self.assertEqual((s.playing, s.play_id), ('a', 'three'))
        s.ack('a', 'ended', 'three')
        self.assertIsNone(s.playing)

    def test_interrupt(self):
        s = Resident([])
        s.ack('briefing', 'playing', 'one')
        s.ack('briefing', 'interrupt', 'one')
        self.assertIsNone(s.play_id)
        self.assertEqual(s.last_event, ('briefing', 'interrupt', 'one'))
