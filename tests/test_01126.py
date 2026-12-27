"""0.11.26 Skills Desk banner fix: partial backend replies never
crash the panel with 'Cannot read properties of undefined (reading
length)'. Reproduced via the fixture bridge stub ({ok: true}) on
SKILLS HUB; guards cover every unguarded .length reachable from
Skills & Desk, the ops drawer, and the dashboard poll banner path.
"""
import os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class SkillsDeskBanner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")

    def test_render_skills_coerces_non_array(self):
        self.assertIn("if (!Array.isArray(skills)) skills = [];", self.html)
        self.assertIn("Array.isArray(s.permissions)", self.html)
        self.assertIn("Array.isArray(s.triggers)", self.html)

    def test_land_and_cardfor_null_safe(self):
        self.assertIn("Array.isArray(ccState?.skills)", self.html)
        self.assertIn("(ccState?.panels || []).findIndex", self.html)
        self.assertIn("for (const line of panel.lines || [])", self.html)

    def test_ops_handlers_guard_lengths(self):
        self.assertNotIn("r.index.length", self.html)
        self.assertNotIn("r.review_queue.length", self.html)
        self.assertNotIn("r.matches.length", self.html)
        self.assertIn("Array.isArray(r.index) ? r.index : []", self.html)
        self.assertIn("Array.isArray(r.matches) ? r.matches : []", self.html)

    def test_ops_call_catches_bridge_failure(self):
        self.assertIn('"OPS> " + action + " failed: "', self.html)

    def test_dashboard_poll_guards_shape(self):
        self.assertIn("if (!Array.isArray(b.jobs)) b.jobs = [];", self.html)
        self.assertIn("if (!Array.isArray(b.memories)) b.memories = [];",
                      self.html)
        self.assertIn("b.identity = b.identity || {};", self.html)

    def test_gallery_and_dry_summary_guard(self):
        self.assertIn("if (!Array.isArray(r.entries)) r.entries = [];",
                      self.html)
        self.assertIn("const b = r.battery || {};", self.html)

    def test_capture_harness_visits_skills_desk(self):
        cap = read("tools", "capture_fixture.py")
        self.assertIn('"nreference", "05-skills-desk"', cap)
        self.assertIn("error banner", cap)


if __name__ == "__main__":
    unittest.main()
