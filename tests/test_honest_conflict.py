import unittest
import test_memory_provenance as fixtures


class Conflict(unittest.TestCase):
    setUp = fixtures.Provenance.setUp

    def test_two_fields(self):
        rows = ["Observatory: cyan", "Observatory: blue", "Beacon: amber", "Beacon: red"]
        (self.f.root / "MEMORY.md").write_text("\n".join(rows))
        r = self.f.ask("Remember Observatory and Beacon?")
        self.assertEqual(r["state"], "conflict")
        self.assertEqual(len(r["citations"]), 2)
        for i, cite in enumerate(r["citations"], 1):
            line = int(cite.split(":")[1].split()[0])
            self.assertIn(f"{rows[line-1]} [{i}]", r["text"])

    def test_sites(self):
        (self.f.root / "MEMORY.md").write_text("Site: https://example.org/a\nSite: https://example.org/b\n")
        self.assertEqual(self.f.ask("Remember site?")["state"], "online")
