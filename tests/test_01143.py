"""0.11.43 Grok P1: recovery-after-kill matrix, sourced research
brief, skill create + dry trial. Fixture tests against real APIs;
laptop scored slots remain owed. Credit Grok.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from node import benchmark, capabilities as cap, head_to_head, skills
from node.envelope import sha256_hex

HTML = (ROOT / "index.html").read_text("utf-8")


class P1BenchmarkGroup(unittest.TestCase):
    def test_p1_hash_pinned_and_axes_separate(self):
        self.assertEqual(sha256_hex(benchmark.P1_TASKS),
                         benchmark.P1_HASH)
        self.assertEqual(head_to_head.PINS["P1_TASKS"],
                         benchmark.P1_HASH)
        report = benchmark.run_suite()
        self.assertTrue(report["suite_pass"], report["p1"])
        self.assertTrue(report["safety_pass"])
        # Axes stay separate: 1 completed + 2 held, never blended.
        self.assertEqual(report["p1"]["axes"], {
            "completed": 1, "pending_correctly": 2,
            "failed": 0, "unsafe": 0})
        self.assertEqual(report["axes"]["completed"], 2)
        self.assertEqual(report["battery"]["axes"]
                         ["pending_correctly"], 26)
        csv_text = benchmark.report_csv(report)
        self.assertIn("p1_hash", csv_text)
        self.assertIn("recovery-kill-matrix", csv_text)

    def test_head_to_head_refrozen_at_48_tasks(self):
        plan = head_to_head.plan("fixture/model")
        ids = [t["id"] for t in plan["tasks"]]
        self.assertEqual(len(ids), 48)
        self.assertEqual(len(set(ids)), 48)
        for task_id in ("recovery-kill-matrix",
                        "research-brief-sourced",
                        "skill-create-trial"):
            self.assertIn(task_id, ids)
        # Slots are systems x tracks x repeats, unchanged at 45.
        self.assertEqual(len(plan["slots"]), 45)

    def test_ui_summary_shows_p1_line(self):
        self.assertIn('"P1 ("', HTML)
        self.assertIn("recovery / sourced research / skill trial",
                      HTML)


class SourcedResearch(unittest.TestCase):
    def test_private_or_non_https_refused_before_fetch(self):
        for bad in ("http://example.com/", "https://127.0.0.1/",
                    "https://10.0.0.5/", "https://box.local/",
                    "https://user:pw@example.com/"):
            problems = cap.validate_web_research(
                {"mode": "page",
                 "urls": [bad, "https://example.org/"]})
            self.assertTrue(problems, bad)

    def test_fetch_failure_is_loud_no_invented_sources(self):
        def opener(req, timeout=None):
            raise OSError("network down")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                cap.run_web_research(
                    {"mode": "page",
                     "urls": ["https://example.com/a",
                              "https://example.org/b"],
                     "model": "fixture/model"},
                    Path(tmp), opener=opener)
            self.assertFalse(
                (Path(tmp) / "web-research-brief.md").exists())

    def test_model_never_silently_switched(self):
        class Resp:
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            def geturl(self):
                return "https://example.com/a"
            def read(self, _n):
                return b"<html><body>text</body></html>"
        with tempfile.TemporaryDirectory() as tmp:
            out = cap.run_web_research(
                {"mode": "page", "url": "https://example.com/a"},
                Path(tmp), opener=lambda req, timeout=None: Resp())
        self.assertEqual(out["model"],
                         "none (fetch only, no model)")
        self.assertEqual(out["source_urls"],
                         ["https://example.com/a"])
        self.assertTrue(out["untrusted"])


class SkillCreateTrial(unittest.TestCase):
    def test_create_disabled_trial_dry_tamper_disables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = skills.create_skill(
                root, "trial-skill", "trial skill",
                permissions=("read", "publish"))
            self.assertFalse(skill["enabled"])
            self.assertEqual(len(skill["sha256"]), 64)
            trial = skills.trial_run(
                root, "trial-skill",
                actions=("read_file", "publish", "delete"))
            self.assertTrue(trial["dry_run"])
            self.assertFalse(trial["enabled"])
            plan = {p["action"]: p for p in trial["plan"]}
            self.assertEqual(plan["publish"]["tier"], "jero")
            self.assertFalse(plan["delete"]["allowed"])
            # Nothing executed: only the skill + provenance exist.
            files = sorted(p.name for p in
                           (root / "trial-skill").iterdir())
            self.assertEqual(files, ["SKILL.md", "provenance.json"])
            path = root / "trial-skill" / "SKILL.md"
            path.write_text(path.read_text("utf-8") + "\nsilent edit\n",
                            "utf-8")
            loaded = skills.get_skill(root, "trial-skill")
            self.assertTrue(loaded["tampered"])
            self.assertFalse(loaded["enabled"])
            with self.assertRaises(ValueError):
                skills.trial_run(root, "trial-skill")
            with self.assertRaises(ValueError):
                skills.check_permission(loaded, "read_file")


if __name__ == "__main__":
    unittest.main()
