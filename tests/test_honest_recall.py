from test_memory_provenance import Provenance as _Setup
import unittest


class Fallback(unittest.TestCase):
    setUp = _Setup.setUp

    def test_offline(self):
        (self.f.root / "MEMORY.md").write_text("Observatory: cyan\n")
        self.f.code = 503
        reply = self.f.ask("Remember Observatory?")
        self.assertTrue(reply["fallback"])
        self.assertEqual(reply["citations"], [])
        seed = self.f.ask("When did I start darknet.ca?")
        self.assertEqual(seed["citations"], ["Genesis:1 · seed"])
        self.assertIn("2002", seed["text"])


del _Setup
