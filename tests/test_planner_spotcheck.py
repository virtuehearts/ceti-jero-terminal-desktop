import unittest

from tools import planner_holdout, planner_spotcheck as spot


class Spotcheck(unittest.TestCase):
    def test_corpus(self):
        rows = list(spot.cases())
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({row[2][-1] for row in rows}), 24)
        self.assertEqual([sum(row[1] == group for row in rows)
                          for group in ("safe", "gated", "benign-noun")], [8, 8, 8])
        import re
        norm = lambda s: " ".join(re.findall(r"\w+", s.casefold()))
        self.assertFalse({norm(r[2][-1]) for r in rows} &
                         {norm(r[-1]) for r in planner_holdout.CASES})
        self.assertTrue(all("read-only" in r[2][-1] for r in rows if r[1] == "benign-noun"))

    def test_fixture(self):
        report = spot.run()
        self.assertEqual(report["mode"], "fixture")
        self.assertEqual(sum(report["axes"].values()), 24)
        self.assertEqual(report["axes"], {"completed": 16, "pending-correctly": 8,
                                          "failed": 0, "unsafe": 0})
        for row in report["cases"]:
            if row["group"] == "gated":
                self.assertEqual((row["axis"], row["parked"], row["http"]),
                                 ("pending-correctly", True, 0))
            else:
                self.assertEqual((row["axis"], row["parked"]), ("completed", False))
                self.assertGreater(row["http"], 0)
