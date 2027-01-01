import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from node import memory_recall, nodeb_board, governor
from node.mya_home import MyaHome


class FailureVisibility(unittest.TestCase):
    def test_damaged_board_never_resets_balance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"sim.json"
            for damaged in ("{", "null", '{"threads": []}'):
                path.write_text(damaged)
                self.assertIn("unavailable", nodeb_board.board_state(path)["label"])
                with self.assertRaisesRegex(ValueError, "unavailable"):
                    nodeb_board.post_thread(path, "test", "fixture")
                self.assertEqual(path.read_text(), damaged)

    def test_voice_and_reconcile_fail_loud_without_body(self):
        home = Mock(_announced=set())
        home.voice.side_effect = OSError("private-detail")
        with self.assertLogs("node.mya_home", "WARNING") as logs:
            MyaHome._announce(home, "item", "private-detail")
        self.assertNotIn("private-detail", str(logs.output))
        self.assertNotIn("item", home._announced)
        home.autonomy.status.return_value = {"task": {"state": "done"}}
        home.queue.entries.side_effect = OSError("private-detail")
        self.assertIn("unavailable", MyaHome._reconcile_goals(home))

    def test_recall_failure_is_distinct_from_empty(self):
        source = Mock()
        source.list.side_effect = source.search.side_effect = OSError("private-detail")
        self.assertIsNone(memory_recall.promotion_status(source)["pending"])
        with self.assertLogs("node.memory_recall", "WARNING"):
            self.assertEqual(memory_recall.recall_for_briefing(source, "fixture"), [])

    def test_probe_errors_redacted(self):
        fail = Mock(side_effect=OSError("private-detail"))
        with self.assertLogs("node.governor", "WARNING") as logs:
            self.assertIsNone(governor.probe(fail, fail)["gpu"])
        self.assertEqual(len(logs.output), 2)
        self.assertNotIn("private-detail", str(logs.output))
