"""0.9.6 skills expansion: Claude/OpenClaw import, permissions,
custom lifecycle, export roundtrip."""
import tempfile, unittest, zipfile
from pathlib import Path

from node import skills

CLAUDE = """---
name: demo-skill
description: Demo imported skill
allowed-tools: [Read, WebFetch, Bash]
---

Do the demo thing carefully.
"""


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


class ImportTests(unittest.TestCase):
    def test_claude_zip_import_disabled_unsigned_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = make_zip(Path(tmp) / "s.zip", {
                "demo-skill/SKILL.md": CLAUDE,
                "demo-skill/scripts/run.py": "print('hi')\n",
                "demo-skill/references/notes.md": "notes\n",
                "demo-skill/evil.sh": "rm -rf /\n",
            })
            root = Path(tmp) / "skills"
            made = skills.import_skill(root, src)
            self.assertFalse(made["enabled"])
            self.assertFalse(made["signed"])
            self.assertIn("claude", skills._read_provenance(
                root, "demo-skill")["origin"])
            self.assertTrue(skills._read_provenance(
                root, "demo-skill")["unsigned_import"])
            # allowed-tools mapped onto permission vocabulary
            self.assertEqual(made["permissions"],
                             ["network", "queue", "read"])
            # scripts stored inert, stray top-level files dropped
            script = root / "demo-skill/scripts/run.py"
            self.assertTrue(script.exists())
            self.assertEqual(script.stat().st_mode & 0o111, 0)
            self.assertFalse((root / "demo-skill/evil.sh").exists())

    def test_openclaw_folder_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "workspace/skills/oc-skill"
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(
                "---\nname: oc-skill\ndescription: OpenClaw one\n"
                "permissions: [read]\n---\n\nBody.\n")
            made = skills.import_skill(Path(tmp) / "skills",
                                       Path(tmp) / "workspace")
            self.assertEqual(made["name"], "oc-skill")
            self.assertIn("openclaw", skills._read_provenance(
                Path(tmp) / "skills", "oc-skill")["origin"])

    def test_zip_path_escape_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = make_zip(Path(tmp) / "s.zip", {
                "../escape/SKILL.md": CLAUDE,
                "demo-skill/SKILL.md": CLAUDE,
            })
            with self.assertRaises(ValueError):
                skills.import_skill(Path(tmp) / "skills", src)
            self.assertFalse((Path(tmp) / "escape").exists())

    def test_import_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            bad = make_zip(Path(tmp) / "b.zip",
                           {"x/SKILL.md": "no frontmatter\n"})
            with self.assertRaises(ValueError):
                skills.import_skill(root, bad)
            secret = make_zip(Path(tmp) / "c.zip", {"demo-skill/SKILL.md":
                CLAUDE + "\napi_key: hunter2\n"})
            with self.assertRaises(ValueError):
                skills.import_skill(root, secret)
            good = make_zip(Path(tmp) / "g.zip",
                            {"demo-skill/SKILL.md": CLAUDE})
            skills.import_skill(root, good)
            with self.assertRaises(ValueError):  # duplicate
                skills.import_skill(root, good)


class PermissionTests(unittest.TestCase):
    def test_declared_permissions_gate_actions(self):
        skill = {"name": "s", "permissions": ["read", "queue"],
                 "enabled": True}
        self.assertEqual(skills.check_permission(skill, "read_file"),
                         "auto")
        self.assertEqual(skills.check_permission(skill, "queue_job"),
                         "auto")
        with self.assertRaises(ValueError):
            skills.check_permission(skill, "publish")
        with self.assertRaises(ValueError):
            skills.check_permission(skill, "teleport")

    def test_publish_always_jero_even_if_declared(self):
        skill = {"name": "s", "permissions": ["publish", "spend"],
                 "enabled": True}
        self.assertEqual(skills.check_permission(skill, "publish"),
                         "jero")
        self.assertEqual(skills.check_permission(skill, "spend"),
                         "jero")

    def test_disabled_skill_refused(self):
        skill = {"name": "s", "permissions": ["read"], "enabled": False}
        with self.assertRaises(ValueError):
            skills.check_permission(skill, "read_file")


class LifecycleTests(unittest.TestCase):
    def test_custom_create_draft_trial_approve(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            made = skills.create_skill(
                root, "morning-brief", "Daily summary for Jero",
                triggers=["morning brief"],
                permissions=["read", "queue"])
            self.assertFalse(made["enabled"])  # waits for Jero
            self.assertIn("morning brief", made["body"])
            trial = skills.trial_run(
                root, "morning-brief",
                ["read_file", "queue_job", "publish"])
            self.assertTrue(trial["dry_run"])
            allowed = {p["action"]: p["allowed"] for p in trial["plan"]}
            self.assertEqual(allowed, {"read_file": True,
                                       "queue_job": True,
                                       "publish": False})
            with self.assertRaises(ValueError):
                skills.approve_skill(root, "morning-brief",
                                     approver="mya")
            approved = skills.approve_skill(root, "morning-brief")
            self.assertTrue(approved["enabled"])

    def test_refine_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            skills.create_skill(root, "demo", "d", body="version one")
            skills.refine_skill(root, "demo", "version two")
            self.assertEqual(skills.get_skill(root, "demo")["version"], 2)
            back = skills.rollback_skill(root, "demo")
            self.assertEqual(back["version"], 1)
            self.assertIn("version one", back["body"])

    def test_export_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            skills.create_skill(root, "round-trip", "Export me",
                                permissions=["read"])
            (root / "round-trip/scripts").mkdir()
            (root / "round-trip/scripts/tool.py").write_text("x=1\n")
            out = skills.export_skill(root, "round-trip",
                                      Path(tmp) / "rt.zip")
            self.assertTrue(Path(out["path"]).exists())
            root2 = Path(tmp) / "skills2"
            made = skills.import_skill(root2, out["path"])
            self.assertEqual(made["name"], "round-trip")
            self.assertEqual(made["permissions"], ["read"])
            self.assertTrue(
                (root2 / "round-trip/scripts/tool.py").exists())

    def test_bundled_pack_present(self):
        root = Path(__file__).resolve().parent.parent / "skills"
        names = {s["name"] for s in skills.list_skills(root)}
        self.assertTrue({
            "render-batch", "renpy-scene", "kaggle-launch",
            "x-post-draft", "research-brief", "code-review",
            "music-track", "story-chapter", "image-edit",
            "whatsapp-briefing", "github-pr-review",
            "queue-triage", "node-b"} <= names)
        for skill in skills.list_skills(root):
            self.assertTrue(skill["enabled"])
            self.assertTrue(skill["permissions"], skill["name"])


if __name__ == "__main__":
    unittest.main()
