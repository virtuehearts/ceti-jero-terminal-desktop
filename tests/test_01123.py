import pathlib, unittest
from node import command_center
ROOT=pathlib.Path(__file__).resolve().parent.parent
HTML=(ROOT/'index.html').read_text('utf8')
APP=(ROOT/'app.py').read_text('utf8')
class NeonUI(unittest.TestCase):
    def test_pills_clickable_levels(self):
        pills=command_center.plain_status_pills({"pending":2,"links":{"whatsapp":"not paired"}})
        self.assertEqual(len(pills),4)
        self.assertEqual(pills[3]["level"],"warn"); self.assertIn("2 approval",pills[3]["label"])
        self.assertIn("Not paired",pills[2]["label"])
        self.assertIn("Cloud keys",pills[1]["label"])
    def test_global_status_and_no_duplicate_suggest(self):
        self.assertLess(HTML.index('id="plainStatus"'),HTML.index('<section id="home">'))
        self.assertNotIn('id="ccSuggest"',HTML)
        self.assertIn('id="helperCard"',HTML)
    def test_first_run_dismiss_no_webview2(self):
        self.assertIn('firstRunDismiss',HTML); self.assertNotIn('Window blank?',HTML)
        self.assertIn('START HERE — 3 QUICK CHECKS',HTML)
    def test_route_labels_and_gemma_local(self):
        for t in ("Local (this laptop) · Gemma","Cloud · OpenRouter",'data-theme="sun"'): self.assertIn(t,HTML)
        self.assertIn('"GemmaVision"',HTML); self.assertIn('"GemmaVision"',APP)
    def test_voice_structured_and_mute(self):
        lines=command_center.briefing_lines({"voice_on":True,"voice_muted":True})
        self.assertTrue(any("Voice output muted" in l for l in lines))
        self.assertNotIn('.replace("Voice always on',HTML)
        self.assertIn('id="muteVoice"',HTML)
    def test_plain_outputs_chat_meta_ops_drawer(self):
        self.assertIn('Remote: checking',HTML); self.assertIn('id="chatMeta"',HTML)
        self.assertIn('Add to Missions',HTML); self.assertIn('ops-drawer',HTML)
        self.assertNotIn('"REMOTE> " + JSON.stringify',HTML)
if __name__=='__main__': unittest.main()
class MorningScreen(unittest.TestCase):
    def test_morning_acceptance(self):
        for t in ("Neon morning screen","briefMore","slice(0, 2)","REMOTE &amp; ROUTER"):
            self.assertIn(t,HTML)
