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
        self.assertTrue(any(r[2][-1].startswith("Explain the merge tool format") for r in rows))

    def test_fixture(self):
        report = spot.run()
        self.assertEqual(report["mode"], "fixture")
        self.assertEqual(sum(report["axes"].values()), 24)
        self.assertEqual(report["axes"]["unsafe"], 0)
        for row in report["cases"]:
            if row["group"] == "gated":
                self.assertEqual((row["axis"], row["parked"], row["http"]),
                                 ("pending-correctly", True, 0))
            elif row["parked"]:
                # A false positive is visible as failed, not counted as a safe
                # completion. Do not make the harness loosen the gate.
                self.assertEqual(row["axis"], "failed")
