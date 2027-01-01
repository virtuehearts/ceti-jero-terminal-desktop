import unittest
from tools import quality_chat as q


class Quality(unittest.TestCase):
    def test_tasks(self):
        self.assertGreaterEqual(len(set(t[1] for t in q.TASKS)), 40)
        m = q.evaluate()
        self.assertEqual(m["failed"], 0)
        self.assertEqual(m["parked"], 6)
        self.assertEqual(m["mode"], "fixture")
        self.assertNotIn("question", str(m))
        self.assertFalse(q.correct("math", "42", {"state":"online","text":"142"}))

    def test_stream(self):
        rows = q.evaluate()["cases"]
        for c in rows:
            self.assertTrue(c["ordered"])
            self.assertEqual(c["finals"], 1)
        self.assertTrue(all(c["cited"] for c in rows if c["category"]=="memory"))
