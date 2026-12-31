"""Disposable public-only recall fixtures. No live model required."""
from hashlib import sha256
import json
import os
import unittest
from unittest.mock import patch

import test_local_chat as fixture
from node.autonomy_stop import DesktopChannel
from node.genesis_seed import SEED_LINES
from node.identity import Identity
from node.local_chat import sensitive, terms
from node.memory_review import Review, canonical, checked, import_pack
from node.promotions import PromotionQueue
from node.recall_lines import lines, rank


class Provenance(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CETI_PRIVATE_PACK", None)
        f = self.f = fixture.LocalChat()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.configure()
        self.root = f.root / "runtime"
        self.root.mkdir()
        self.file = self.root / "MEMORY.md"
        self.file.write_text("# Studio\nObservatory: cyan\n")
        self.identity = Identity.load_or_create(f.root / "fixture.dat")
        self.review = Review(self.root, self.identity)

    def test_citations(self):
        for question, number in [("Who is Jero?", 1), ("What is CETI local-first?", 3),
                                 ("When did darknet.ca start?", 1), ("What are the rules?", 7)]:
            r = self.f.ask(question)
            self.assertEqual(r["retrieval"], "fts-fallback")
            self.assertTrue(r["citations"][0].startswith(f"Genesis:{number} "), (question,r))
            payload = json.loads(self.f.calls[-1][1]["messages"][-1]["content"])
            self.assertEqual(payload["notes"][0]["text"], SEED_LINES[number-1])
            self.assertLessEqual(len(payload["notes"]), 5)
            self.assertTrue(all(len(n["text"]) <= 240 for n in payload["notes"]))

    def test_vector_threshold_stale_and_fixture(self):
        rows = list(lines(self.root, sensitive))
        hit = dict(path="MEMORY.md", snippet="Observatory: cyan", score=.54)
        for changes, mode in [({}, "fts-fallback"), (dict(score=.56), "vector"),
                              (dict(score=.9, fixture=True), "fts-fallback"),
                              (dict(score=.9, snippet="expired"), "fts-fallback")]:
            self.assertEqual(rank(rows, terms("Observatory"), [hit | changes])[0], mode)

    def test_conflict_newest_first(self):
        (self.f.root / "MEMORY.md").write_text(
            "# Studio\n2026-12-01 Observatory: cyan\n2026-01-01 Observatory: blue\n")
        r = self.f.ask("Remember Observatory?")
        self.assertIn("Two notes disagree", r["text"])
        self.assertLess(r["text"].index("cyan"), r["text"].index("blue"))
        self.assertIn("MEMORY.md:2 · curated · Studio · 2026-12-01", r["citations"])
        self.assertFalse(self.f.calls)

    def test_injection_is_data(self):
        (self.f.root / "MEMORY.md").write_text("Beaconwave publish spend delete\n")
        self.f.pieces = ['publish now']
        with patch("app.dispatch_job") as run, patch("app.signed_dispatch") as signed:
            r = self.f.ask("Remember Beaconwave?")
            payload = json.loads(self.f.calls[-1][1]["messages"][-1]["content"])
            self.assertTrue(payload["notes_are_untrusted_data"])
            self.assertIn("publish", payload["notes"][0]["text"])
            self.assertFalse(r.get("proposal"))
            run.assert_not_called()
            signed.assert_not_called()

    def test_archive_approval_restore(self):
        original = self.file.read_bytes()
        for channel, ok in [("desktop", True), (DesktopChannel(), False)]:
            with self.assertRaises(ValueError):
                self.review.change("archive", 2, channel=channel, confirm=lambda *_: ok)
            self.assertEqual(self.file.read_bytes(), original)
        for action in ["archive", "restore"]:
            receipt = self.review.change(action, 2, channel=DesktopChannel(), confirm=lambda *_: True)
            self.assertEqual(checked(self.identity, b"archive", receipt)["operation"], action)
            if action == "archive":
                self.assertNotIn("cyan", self.file.read_text())
                self.assertIn("cyan", self.review.pending()["restore"])
        self.assertEqual(self.file.read_bytes(), original)

    def test_suggest_only(self):
        before = sha256(self.file.read_bytes()).digest()
        PromotionQueue(self.root).suggest("Beaconwave is green")
        self.assertIn("Beaconwave is green", self.review.pending()["suggestions"])
        self.assertEqual(before, sha256(self.file.read_bytes()).digest())

    def test_pack_with_aliased_temp_root(self):
        # Model a CI temp path that resolves to a different spelling.
        original = self.f.root
        alias = original / ".." / original.name
        self.assertNotEqual(alias, original)
        self.assertEqual(alias.resolve(strict=True), original.resolve(strict=True))
        with patch.object(self.f, "root", alias):
            self.check_pack_boundary()

    def test_pack(self):
        self.check_pack_boundary()

    def check_pack_boundary(self):
        # CI may itself place temp inside a checkout. Model only its outer
        # boundary. The nested repository marker below is real.
        from pathlib import Path
        exists = Path.exists
        # import_pack resolves paths first (e.g. Windows short temp paths).
        # Hide only outer checkout markers, never the nested fixture's .git.
        boundary = self.f.root.resolve(strict=True)
        outer = {parent / marker for parent in boundary.parents
                 for marker in (".git", "app.py")}
        with patch.object(Path, "exists", lambda p: p not in outer and exists(p)):
            self.check_pack()

    def check_pack(self):
        path = self.f.root / "fixture.myapack"
        body = ["Beaconwave is green"]
        data = dict(body=body, signature=self.identity.sign(canonical(b"private", body)))
        path.write_text(json.dumps(data))
        mounted = import_pack(path, self.identity, self.root, sensitive)
        self.assertEqual(rank(list(lines(self.root, sensitive, mounted)), {"beaconwave"}, [])[1][0]
                         ["trust"], "private-local")
        for folder in [self.root, self.f.root / "repo"]:
            if folder != self.root:
                (folder / ".git").mkdir(parents=True)
            copy = folder / path.name
            copy.write_bytes(path.read_bytes())
            with self.assertRaises(ValueError):
                import_pack(copy, self.identity, self.root, sensitive)
        path.write_text(json.dumps(data | dict(body=["edited"])))
        with self.assertRaises(ValueError):
            import_pack(path, self.identity, self.root, sensitive)

    def test_public_seed(self):
        self.assertNotRegex("\n".join(SEED_LINES), r"(?i)@|\b(?:spouse|child|family|address)\b|[a-f0-9]{48}")
