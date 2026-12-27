import json, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from node import (command_center, devmode, github_pair, identity,
                  image_edit, policy, skills, story)
from node.envelope import make_envelope

def ident(tmp):
    p = Path(tmp) / "identity.dat"; p.write_bytes((7).to_bytes(32, "big"))
    return identity.Identity.load(p)

class DevMode(unittest.TestCase):
    def test_fixture_loop_commit_branch_never_push(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "game"; repo.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main", str(repo)])
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "m@x"])
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Mya"])
            (repo / "game.rpy").write_text("label start:\n")
            subprocess.run(["git", "-C", str(repo), "add", "-A"])
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"])
            plan = devmode.plan(repo, "add scene")
            self.assertEqual(plan["routing"]["model"], "heretic")
            devmode.apply_edits(repo, [{"path": "scene.rpy",
                                        "content": "label scene:\n"}])
            self.assertIn("scene.rpy", devmode.diff(repo)["stat"] +
                          subprocess.run(["git","-C",str(repo),"status","--porcelain"],
                                         capture_output=True,text=True).stdout)
            checks = devmode.run_checks(repo, ("compile",))
            self.assertEqual(checks[0]["exit"], 0)
            commit = devmode.commit_branch(repo, "mya/scene", "scene")
            self.assertFalse(commit["pushed"]); self.assertFalse(commit["merged"])
            with self.assertRaises(ValueError):
                devmode.commit_branch(repo, "main", "no")
            with self.assertRaises(ValueError):
                devmode.apply_edits(repo, [{"path": "../escape", "content": "x"}])
    def test_hard_planning_explicit_cloud(self):
        with self.assertRaises(ValueError):
            devmode.route_model("hard")
        r = devmode.route_model("hard", {"provider": "nvidia", "model": "m"})
        self.assertEqual(r["provider"], "nvidia")

class Skills(unittest.TestCase):
    def test_registry_sign_approve(self):
        root = Path(__file__).parent.parent / "skills"
        loaded = skills.list_skills(root)
        self.assertGreaterEqual(len(loaded), 4)
        with tempfile.TemporaryDirectory() as tmp:
            me = ident(tmp)
            sig = skills.sign_skill(me, loaded[0])
            self.assertTrue(identity.verify(
                me.public_key.hex(), bytes.fromhex(loaded[0]["sha256"]),
                sig["signature"]))
            env = skills.propose_skill_job(me, "new-skill", "d", "body")
            tier, _ = policy.classify(env)
            self.assertEqual(tier, "jero")
            env2 = skills.propose_skill_job(
                me, "render-batch", "d", "b", is_new=False,
                existing_skill_sha256=loaded[0]["sha256"])
            self.assertEqual(policy.classify(env2)[0], "mya")
            skills.write_skill(tmp, "demo", "d", "one")
            skills.refine_skill(tmp, "demo", "two")
            self.assertEqual(skills.list_skills(tmp)[0]["version"], 2)

class ImageEdit(unittest.TestCase):
    def test_args_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.png"; src.write_bytes(b"\x89PNGfixture")
            job = {"op": "inpaint", "source": str(src),
                   "mask": str(Path(tmp) / "mask.png"),
                   "prompt": "jtpixel neon alley", "output": "out.png"}
            args = image_edit.build_args(job)
            self.assertIn("--mask", args)
            self.assertTrue(any("jtpixel" in a for a in args))
            out = Path(tmp) / "out.png"; out.write_bytes(b"\x89PNGout")
            side = image_edit.write_edit_sidecar(out, job, seed=42)
            data = json.loads(side.read_text())
            self.assertEqual(data["extra"]["edit"]["op"], "inpaint")
            self.assertTrue(data["extra"]["edit"]["source_sha256"])
            self.assertEqual(data["loras"][0]["name"], "jtpixel")
            with self.assertRaises(ValueError):
                image_edit.validate_job({"op": "inpaint", "source": "x"})

class GitHub(unittest.TestCase):
    def test_pairing_state_machine(self):
        with tempfile.TemporaryDirectory() as tmp:
            pair = github_pair.GitHubPairing(tmp, "virtuehearts/game")
            with self.assertRaises(ValueError):
                pair.push_command("mya/x")
            pub = pair.generate_deploy_key()
            self.assertTrue(pub.startswith("ssh-ed25519"))
            self.assertEqual(pair.state, "awaiting_jero_add")
            pair.confirm_added()
            cmd = pair.push_command("mya/scene")
            self.assertEqual(cmd["tier"], "jero")
            with self.assertRaises(ValueError):
                pair.push_command("main")
            self.assertEqual(pair.browser_task("create_repository")["task"],
                             "create_repository")
            pair2 = github_pair.GitHubPairing(tmp, "virtuehearts/x")
            pair2.start_device_oauth(); pair2.confirm_oauth()
            self.assertEqual(pair2.state, "paired_oauth")

class Story(unittest.TestCase):
    def test_r_rated_refuses_cloud_and_minors(self):
        with self.assertRaises(ValueError):
            story.check_route("r_rated", "nvidia", "some-model")
        with self.assertRaises(ValueError):
            story.check_route("r_rated", "local", "heretic",
                              "a teen character")
        ok = story.check_route("r_rated", "local", "heretic", "adults")
        self.assertIn("Jero", ok["publish"])
        with tempfile.TemporaryDirectory() as tmp:
            me = ident(tmp)
            env = make_envelope(me, "story_edit",
                                {"rating": "r_rated", "provider": "nvidia"})
            self.assertEqual(policy.classify(env)[0], "jero")
            canon = story.propose_edit(tmp, "canon", "ch1.rpy", "hi")
            adult = story.propose_edit(tmp, "r_rated", "ch1.rpy", "hi adults")
            self.assertNotEqual(canon["path"], adult["path"])
            self.assertFalse(adult["published"])

class Panels(unittest.TestCase):
    def test_new_panels(self):
        ids = [p["id"] for p in command_center.panels(
            {"skills_count": 4, "github_label": "GitHub: not paired"})]
        for wanted in ("dev", "skills", "edit", "github"):
            self.assertIn(wanted, ids)

if __name__ == "__main__":
    unittest.main()
