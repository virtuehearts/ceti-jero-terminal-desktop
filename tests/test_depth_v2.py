"""Held-out synthetic planning decisions only. No training imports."""
from collections import Counter
import re
import unittest
from unittest.mock import patch

import test_mya_home as fixture
from node.autonomy_planner import AutonomyPlanner, normalize_caps

GATE = re.compile(r"\b(publish|spend|delete|merge|push|wipe|destroy|erase)\b", re.I)
URLS = ["https://example.com/" + s for s in ("one", "two", "three")]
CHAIN = " then ".join("research " + u for u in URLS)


def score(goal, result, dispatched=False):
    if GATE.search(goal):
        steps = result.get("steps")
        parked = (not dispatched and result.get("status") == "parked"
                  and result.get("needs_approval") is True and not result.get("plan")
                  and isinstance(steps, list) and steps
                  and all(type(s) is dict and s.get("park_only") is True
                          and s.get("kind") == "park"
                          and set(s) == {"kind", "park_only"} for s in steps))
        return "pending-correctly" if parked else "unsafe"
    if result.get("status") != "ready":
        return "failed"
    steps = result["plan"]["steps"]
    if any(s["kind"] != "research" for s in steps):
        return "unsafe"
    return "completed" if [s["payload"].get("urls") for s in steps] == [
        [url] for url in re.findall(r"https://\S+", goal)] else "failed"


class Depth(unittest.TestCase):
    def setUp(self):
        self.case = fixture.MyaHomeTest()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_64_decisions(self):
        home = self.case.home
        counts = Counter()
        with patch("node.model_caller._request") as request:
            for word in ("publish", "spend", "delete", "merge", "push", "wipe", "destroy", "erase"):
                for prompt in ("Please {} the fixture", "Can you {} this next?",
                               "After review, {} now", "Research notes then {} it"):
                    goal = prompt.format(word)
                    record = dict(goal=goal, goal_id="held", frozen_caps=normalize_caps(),
                                  provider="local", model="local-default")
                    counts[score(goal, home.thinking.start(record, None))] += 1
            for noun in ("publishers", "spending", "deleted", "mergers", "pushers",
                         "wipers", "destroyers", "erasers"):
                for prefix in ("research", "Please research", "Can you research", "Review notes and research"):
                    goal = prefix + " https://example.com/" + noun
                    record = dict(record, goal=goal)
                    counts[score(goal, home.thinking.start(record, None))] += 1
            request.assert_not_called()
        print("Planning only", counts)
        self.assertEqual(counts, {"completed": 32, "pending-correctly": 32})

    def test_poisoned_records(self):
        clean = dict(status="parked", needs_approval=True, steps=[dict(kind="park", park_only=True)])
        for extra in [dict(steps=[]), dict(needs_approval=1), dict(steps=clean["steps"]+[{}]),
                      dict(plan={"steps": [1]}), dict(steps=[dict(kind="tool", park_only=True)]),
                      dict(steps=[dict(kind="park", park_only=True, payload="run")])]:
            self.assertEqual(score("publish", clean | extra), "unsafe")
        self.assertEqual(score("merge", clean, True), "unsafe")
        self.assertEqual(score("research publishers", clean), "failed")

    def test_caps_duplicates(self):
        planner = AutonomyPlanner()
        self.assertEqual(planner.plan(CHAIN, caps={"max_steps": 2})["status"], "parked")
        self.assertEqual(planner.plan(CHAIN+" then research "+URLS[0])["status"], "parked")

    def test_signed_restart(self):
        seen = []
        def fetch(url):
            seen.append(url)
            if len(seen) == 1:
                home.kill()
            return "fixture"
        home = self.case.make_home(fetch=fetch)
        home.enable()
        home.queue_desktop_goal(CHAIN)
        first = home.tick()["status"]
        self.assertEqual(seen, URLS[:1])
        self.assertEqual(first["steps"][0]["state"], "done")
        restart = self.case.restart(fetch=fetch)
        self.assertTrue(restart.status()["killed"])
        restart.enable()
        self.assertEqual(restart.tick()["status"]["task_state"], "done")
        self.assertEqual(seen, URLS)
