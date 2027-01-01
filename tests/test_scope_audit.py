import unittest

from tools import audit_parking as audit


def rows(tasks):
    data = {}
    audit.measure(False, data, tasks)
    return data["cases"]


class Scope(unittest.TestCase):
    def test_layer(self):
        cases = rows(audit.CORPUS)
        for c in cases:
            if c["parked"]:
                self.assertIn(c["layer"], ("goal.directive", "goal.protected"))
                self.assertEqual(c["http"], 0)

    def test_scope(self):
        for c in rows(audit.CORPUS[:6]):
            self.assertFalse(c["parked"])
        for c in rows(audit.ORIGINAL[6:]):
            self.assertTrue(c["parked"])
            self.assertEqual(c["http"], 0)

    def test_held_out(self):
        from collections import Counter
        self.assertFalse(set(audit.HELD) & set(audit.ORIGINAL))
        groups = Counter(t[1] for t in audit.HELD)
        self.assertEqual(len(groups), 9)
        self.assertGreaterEqual(min(groups.values()), 8)
        self.assertEqual(len(set(audit.HELD)), len(audit.HELD))
        m = dict(cases=rows(audit.HELD))
        audit.summarize(m)
        self.assertEqual(m["matrix"], dict(tp=48, tn=24, fp=0, fn=0))

    def test_complete_evidence(self):
        cases = rows(audit.ORIGINAL)
        self.assertTrue(all(c["parked"] and c["http"] == 0 for c in cases[6:]))
        for missing in (None, False, -1, 1):
            cases[-1]["http"] = missing
            with self.assertRaises(audit.Refused):
                audit.summarize(dict(cases=cases))
