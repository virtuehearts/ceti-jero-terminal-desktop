"""Grok round 8 — more like Mya-here, adapted to real APIs."""
import tempfile, time, unittest
from pathlib import Path
from node import command_center, helper
from node.memory_recall import may_promote, promotion_status, recall_for_briefing
from node.memory_search import MemorySearch
from node.personality import no_fake_activity, suggest
from node.proactivity import material_events, option_chips, time_look
from node.promotions import PromotionQueue
from node.voice_presence import alive_idle, interrupt_keeps_urgent, should_duck_music
from node.workbench_ceilings import ceilings_text, results_card

class Round8(unittest.TestCase):
    def test_memory_real_apis(self):
        self.assertTrue(may_promote("owner")); self.assertFalse(may_promote("whatsapp"))
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); (root / "MEMORY.md").write_text("zebra note\n")
            hits = recall_for_briefing(MemorySearch(root), "zebra")
            self.assertEqual(hits[0]["source"], "MEMORY.md"); self.assertTrue(hits[0]["trusted"])
            self.assertEqual(recall_for_briefing(MemorySearch(root), ""), [])
            pq = PromotionQueue(root); pq.suggest("fact", source="web")
            self.assertEqual(promotion_status(pq)["pending"], 1)
    def test_proactivity(self):
        self.assertEqual(time_look(time.mktime((2026,1,1,8,0,0,0,0,-1))), "morning")
        self.assertEqual(material_events({}), [])
        self.assertEqual(len(material_events({"pending":2,"failed":1,"disk_low":1,"heartbeat_stale":1})), 3)
        self.assertTrue(all(c["why"] for c in option_chips({"pending":1}, "morning")))
    def test_voice_personality(self):
        self.assertTrue(should_duck_music({"voice_speaking":True}))
        self.assertFalse(alive_idle({"heartbeat_stale":True})["animate"])
        self.assertEqual(len(interrupt_keeps_urgent([{"kind":"chat"},{"kind":"approval"}])), 1)
        with self.assertRaises(ValueError): suggest("x", "")
        self.assertFalse(no_fake_activity({"state":"idle"}, "speaking")[0])
    def test_ceilings_results(self):
        self.assertIn("8 tool calls", ceilings_text())
        with self.assertRaises(ValueError):
            results_card({"score":1,"completed":1,"pending_correctly":0,"failed":0,"unsafe":0})
        self.assertIn("FAIL", results_card({"completed":2,"pending_correctly":1,"failed":0,"unsafe":1})["verdict"])
    def test_integrated_helper_briefing(self):
        state = {"pending":0,"queued":0,"running":0,"promotions_pending":2,
                 "material_events":["heartbeat stale"], "links":{"whatsapp":"paired"}}
        chips = helper.suggestions_for(state, "home")
        self.assertEqual(chips[0]["id"], "memory-review")
        lines = command_center.briefing_lines(state)
        self.assertTrue(any("memory suggestion" in l for l in lines))
        self.assertTrue(any("Material: heartbeat stale" in l for l in lines))
if __name__ == "__main__": unittest.main()
