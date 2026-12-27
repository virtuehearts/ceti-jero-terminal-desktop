import tempfile, unittest
from pathlib import Path
from node import planner, presence, gallery, loras, remote, comparison

class Improvement7(unittest.TestCase):
    def test_why_and_escalation(self):
        specs = planner.plan({"kind": "render", "images": 4})
        self.assertTrue(specs[0]["why"])
        self.assertEqual(planner.proposal_summary(specs[0]), "batch of 4, seed random")
        bad, problems = planner.validate_draft(
            [{"step": "pub", "job_type": "publish", "payload": {}, "cost": {}}])
        self.assertTrue(any("escalation" in p for p in problems))
        self.assertIn("Jero", planner.plan_escalation(
            [{"step": "pub", "job_type": "publish"}]))
    def test_resume_slice(self):
        specs = planner.plan({"kind": "kaggle", "topic": "t", "kernel": "k"})
        out, note = planner.resume_from_step(specs, "draft")
        self.assertEqual([s["step"] for s in out], ["launch-resume", "analyze-resume"])
        self.assertIn("nothing auto-run", note)
    def test_presence_stale_music_briefing(self):
        stale = presence.presence_state({"heartbeat_age_s": 99999})
        self.assertEqual(stale["state"], "stale"); self.assertFalse(stale["animate"])
        both = presence.presence_state({"voice_speaking": True, "music_playing": True})
        self.assertEqual(both["state"], "speaking")
        self.assertEqual(presence.briefing_summary([]), ["quiet"])
        self.assertEqual(len(presence.briefing_summary(list("abcde"))), 3)
    def test_gallery_archive_and_lora_pin(self):
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "a.png"; img.write_bytes(b"x")
            gallery.write_sidecar(img, "p", 1, "m")
            out = gallery.curate(img, "archive")
            self.assertTrue(Path(out["moved_to"]).exists())
            self.assertEqual(len(out["sidecar_sha256"]), 64)
        root = Path(__file__).resolve().parent.parent
        self.assertFalse(loras.second_lora_check(root, "nope", "0"*64)["ok"])
        self.assertIn("not pinned", loras.second_lora_check(root, "nope", "0"*64)["reason"])
    def test_remote_and_proof(self):
        self.assertIn("needs desktop approval",
                      remote.proposal_label({"job_type": "render_batch"}))
        acc, ref = remote.dedupe_offline([{"nonce": "n1"}, {"nonce": "n1"}])
        self.assertEqual((len(acc), len(ref)), (1, 1))
        self.assertTrue(comparison.validate_results({"score": 9}))
        self.assertEqual(comparison.validate_results(
            {a: 0 for a in comparison.RESULT_AXES}), [])
        self.assertIn("Laptop execution owed", comparison.PRESENTATION_TEMPLATE)
if __name__ == "__main__":
    unittest.main()
