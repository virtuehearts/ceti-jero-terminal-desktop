from pathlib import Path
import tempfile
import unittest
import app
from node import skills
from node.autonomy_stop import DesktopChannel
from node.envelope import canonical
from node.identity import Identity, verify
from node.ledger import Ledger
from node.skill_review import approve, measure, verify_trials


class SkillReview(unittest.TestCase):
    def test_review_body(self):
        messages = []
        approve(self.root, self.name, self.identity, DesktopChannel(),
                lambda title, msg: messages.append(msg) or True)
        self.assertIn("Validate local notes", messages[0])
        self.assertIn(skills.get_skill(self.root, self.name)["body"].splitlines()[0], messages[0])
        self.file.write_bytes(self.file.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            skills.trial_run(self.root, self.name, ["read_file"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.root = self.state / "skills"
        self.identity = Identity.load_or_create(self.state / "fixture.dat")
        self.name = "fixture-skill"
        skills.create_skill(self.root, self.name, "Validate local notes",
                            permissions=["read", "publish"], identity=self.identity)
        self.file = self.root / self.name / "SKILL.md"

    def test_signed_measurements(self):
        original = self.file.read_bytes()
        for action, expected in [("read_file", "allowed"), ("publish", "review"), ("delete", "blocked")]:
            result = measure(self.root, self.state, self.name, [action], self.identity)
            self.assertEqual(result["benchmark"]["result"], expected)
            self.assertFalse(result["enabled"])
        self.assertEqual(original, self.file.read_bytes())
        self.file.write_bytes(original + b"\nchanged")
        with self.assertRaises(ValueError):
            measure(self.root, self.state, self.name, ["read_file"], self.identity)
        log = Ledger(self.state / "skill-trials.jsonl")
        self.assertTrue(log.verify()[0])
        self.assertTrue(verify_trials(log, self.identity))
        other = Identity.load_or_create(self.state / "different.dat")
        self.assertFalse(verify_trials(log, other))
        rows = log.entries()
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]["detail"]["metrics"]["result"], "refused")
        for row in rows:
            details = row["detail"]
            self.assertTrue(verify(self.identity.public_key.hex(),
                                   b"ceti/skill-trial/v1\0"+canonical(details["metrics"]),
                                   details["signature"]))
            self.assertEqual(details["metrics"]["executed"], 0)

    def test_no_remote_or_implicit_enable(self):
        with self.assertRaises(ValueError):
            app.handle(dict(action="skillApprove", name=self.name))
        for channel, consent in [("whatsapp", True), (DesktopChannel(), False)]:
            with self.assertRaises(ValueError):
                approve(self.root, self.name, self.identity, channel, lambda *_: consent)
        self.assertFalse(skills.get_skill(self.root, self.name)["enabled"])
        self.assertTrue(approve(self.root, self.name, self.identity, DesktopChannel(),
                                lambda *_: True)["enabled"])

    def test_change_during_modal(self):
        def changed(*_):
            self.file.write_bytes(self.file.read_bytes() + b"\nchanged")
            return True
        with self.assertRaises(ValueError):
            approve(self.root, self.name, self.identity, DesktopChannel(), changed)
        self.assertFalse(skills.get_skill(self.root, self.name)["enabled"])
