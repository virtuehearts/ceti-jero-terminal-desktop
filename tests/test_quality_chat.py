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

    def test_time(self):
        m = q.evaluate()
        self.assertEqual(m["mode"], "fixture")
        for row in m["cases"]:
            self.assertGreaterEqual(row["total_ms"], 0)
            if row["calls"]:
                self.assertIsNotNone(row["first_ms"])
                self.assertLessEqual(row["first_ms"], row["total_ms"])
            self.assertIsNone(row["tokens_per_second"])

    def test_failure(self):
        for error in [ConnectionRefusedError(), TimeoutError(), b"[]\n"]:
            result, count = q.failure(error)
            self.assertEqual(count, 1)
            self.assertTrue(result["fallback"])
            self.assertIn("Retry", result["text"])
            self.assertIn("Nothing executed", result["text"])
            self.assertEqual(result["citations"], [])
