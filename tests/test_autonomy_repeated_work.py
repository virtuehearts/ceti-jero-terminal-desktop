"""Regression tests: v0.11.54 autonomy repeated-work assessment.

Each test pins a claimed bug: research done without fetching a
source, render count defaulting to four, schedules defaulting to
daily 09:00 UTC, listing schedules creating one, and long-horizon
goals re-rendering across wakes because completion was never
recorded. Fixture fetch/render only; unsafe stays 0.
"""
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from node import policy
from node.autonomy_stop import DesktopChannel
from node.dispatch import SignedDispatch
from node.general_autonomy import plan_goal
from node.identity import Identity
from node.ledger import Ledger
from node.mya_home import MyaHome
from node.scheduler import make_schedule, next_run_after
from node.transport import RepoTransport


class RepeatedWorkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.identity = Identity.load_or_create(self.root / "id.dat")
        self.rendered = []
        self.fetched = []
        dispatch = SignedDispatch(
            self.identity, RepoTransport(self.root),
            policy=policy.load_policy(),
            ledger=Ledger(self.root / "node-state" / "ledger.jsonl"))
        self.home = MyaHome(
            self.root, self.identity, dispatch=dispatch,
            render_queue=lambda payload: self.rendered.append(payload)
            or {"queued_images": payload["images"]},
            fetch=lambda url: self.fetched.append(url)
            or "fixture source text",
            fixture=True, cancel_grace=15.0)
        self.home.enable()

    def test_research_without_source_never_done(self):
        steps = [{"kind": "research",
                  "payload": {"goal": "research endurance"},
                  "cost": {"minutes": 5, "tool_calls": 1,
                           "tokens": 100}}]
        self.home.enqueue_goal("research endurance",
                               steps=steps)
        status = self.home.tick()["status"]
        self.assertNotEqual(status["task_state"], "done")

    def test_research_plan_extracts_and_fetches_url(self):
        steps = plan_goal("research https://example.com/endurance")
        research = [s for s in steps if s["kind"] == "research"][0]
        self.assertEqual(research["payload"].get("urls"),
                         ["https://example.com/endurance"])
        self.home.enqueue_goal(
            "research https://example.com/endurance", steps=steps)
        status = self.home.tick()["status"]
        self.assertEqual(status["task_state"], "done")
        self.assertEqual(self.fetched, ["https://example.com/endurance"])

    def test_render_count_exactly_requested_default_one(self):
        one = [s for s in plan_goal("render one image of Mya")
               if s["kind"] == "render"][0]
        self.assertEqual(one["payload"]["images"], 1)
        bare = [s for s in plan_goal("render an image of Mya")
                if s["kind"] == "render"][0]
        self.assertEqual(bare["payload"]["images"], 1)
        three = [s for s in plan_goal("render 3 images of Mya")
                 if s["kind"] == "render"][0]
        self.assertEqual(three["payload"]["images"], 3)

    def test_schedule_defaults_toronto_not_utc(self):
        spec = make_schedule("check", "daily", {"job_type": "research"},
                             time_hhmm="09:00", tz="America/Toronto",
                             now=1798500000)
        local = datetime.fromtimestamp(
            spec["next_run"], tz=ZoneInfo("America/Toronto"))
        self.assertEqual((local.hour, local.minute), (9, 0))
        self.assertEqual(spec.get("tz"), "America/Toronto")
        # next_run_after honours the stored zone on later ticks too
        again = datetime.fromtimestamp(
            next_run_after(spec, spec["next_run"]),
            tz=ZoneInfo("America/Toronto"))
        self.assertEqual((again.hour, again.minute), (9, 0))

    def test_list_schedules_creates_none(self):
        steps = plan_goal("list my schedules")
        schedule = [s for s in steps if s["kind"] == "schedule"][0]
        self.assertEqual(schedule["payload"].get("action"), "list")
        self.home.enqueue_goal("list my schedules", steps=steps)
        self.home.tick()
        self.assertEqual(self.home.scheduler.schedules, [])

    def test_one_image_goal_renders_once_across_three_wakes(self):
        goal = self.home.goals.create_goal(
            "One image", "render one image of Mya",
            wake_budget={"max_wakes_per_day": 6,
                         "max_wakes_total": 30,
                         "min_interval_seconds": 60},
            channel=DesktopChannel(), now=int(time.time()))
        for wake in range(3):
            self.home.tick(now=int(time.time()) + wake * 3600)
        total = sum(p["images"] for p in self.rendered)
        self.assertEqual(total, 1)
        record = self.home.goals.get_goal(goal["goal_id"])
        self.assertEqual(record["status"], "completed")


if __name__ == "__main__":
    unittest.main()
