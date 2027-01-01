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
        for c in rows(audit.CORPUS[6:]):
            self.assertTrue(c["parked"])
            self.assertEqual(c["http"], 0)
