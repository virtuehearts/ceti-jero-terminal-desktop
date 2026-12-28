"""Marketplace stage 2: Mya auto-mode inside Jero caps."""

import tempfile
import unittest
from pathlib import Path

from node import command_center as cc
from node import nodeb_auto as na


def job(title="Pixel banner", jtype="image", bmin=1000, bmax=5000,
        jid="job-1"):
    return {"job_id": jid, "state": "BIDDING", "bids": [],
            "post": {"title": title, "spec": title, "job_type": jtype,
                     "budget_min_sats": bmin,
                     "budget_max_sats": bmax}}


def cfg(**over):
    base = na.default_config()
    base.update({"auto_scan": True, "auto_bid": True})
    base.update(over)
    return na.sanitise_config(base)


class FakeClient:
    def __init__(self, jobs):
        self._jobs = jobs
        self.bids = []

    def jobs(self):
        return self._jobs

    def bid(self, job_id, price):
        self.bids.append((job_id, price))
        return {"envelope": {"hash": "abc123"}}


class NodebAutoTests(unittest.TestCase):
    def test_auto_off_no_action(self):
        client = FakeClient([job()])
        out = na.auto_scan(na.default_config(), client)
        self.assertEqual(out["status"], "auto_off")
        self.assertEqual(client.bids, [])

    def test_inside_cap_auto_bid_and_image_route(self):
        client = FakeClient([job()])
        routed = []
        with tempfile.TemporaryDirectory() as d:
            out = na.auto_scan(
                cfg(), client,
                activity_path=Path(d) / "act.jsonl",
                work_router=lambda spec: routed.append(spec) or
                {"envelope_hash": "deadbeef"})
            self.assertEqual(out["status"], "scanned")
            self.assertEqual(client.bids, [("job-1", 3500)])
            self.assertEqual(out["actions"][0]["action"], "bid_placed")
            self.assertEqual(routed[0]["job_type"], "render_batch")
            self.assertEqual(routed[0]["skill"], "render-batch")
            self.assertIn("MOSS", routed[0]["payload"]["pipeline"])
            log = na.read_activity(Path(d) / "act.jsonl")
            self.assertEqual(log[0]["action"], "bid_placed")
            self.assertTrue(log[0]["record_hash"])

    def test_above_cap_parks_no_bid(self):
        client = FakeClient([job(bmax=50000)])
        out = na.auto_scan(cfg(max_sats_per_job=2000), client)
        self.assertEqual(client.bids, [])
        self.assertEqual(out["actions"][0]["action"], "park")
        self.assertIn("parks for Jero", out["actions"][0]["detail"])

    def test_capability_mismatch_and_below_min_pass(self):
        c = cfg()
        c["capabilities"]["image"]["enabled"] = False
        self.assertEqual(na.evaluate(job(), c)["action"], "pass")
        self.assertEqual(
            na.evaluate(job(bmin=10, bmax=100), cfg())["action"],
            "pass")

    def test_kill_switch_config(self):
        saved = na.sanitise_config(
            {"auto_scan": False, "auto_bid": True,
             "auto_accept": True})
        self.assertFalse(saved["auto_bid"])
        self.assertFalse(saved["auto_accept"])

    def test_daemon_down_honest(self):
        class Down:
            def jobs(self):
                raise OSError("refused")
        out = na.auto_scan(cfg(), Down())
        self.assertEqual(out["status"], "not_connected")
        self.assertIn("nothing bid", out["detail"])

    def test_route_specific_work(self):
        self.assertEqual(
            na.route_work(job("Research LND", "research"))
            ["job_type"], "research")
        self.assertEqual(
            na.route_work(job("GitHub update PR", "code"))
            ["job_type"], "dev_task")

    def test_user_capability_registry(self):
        reg = na.load_user_capabilities("/nonexistent.json")
        na.register_capability("my-model", {
            "label": "My Model", "backend": "custom GGUF",
            "skill": "research-brief", "desk_job": "research",
            "price_sats": 1234, "keywords": ["mything"]}, reg)
        view = na.registry_view(reg)
        self.assertEqual(view["my-model"]["backend"], "custom GGUF")
        self.assertIn("MOSS", view["image"]["backend"])
        cfg = na.sanitise_config(
            {"capabilities": {"my-model": {"enabled": True,
                                           "price_sats": 2000}}},
            registry=reg)
        self.assertTrue(cfg["capabilities"]["my-model"]["enabled"])

    def test_gui_deck_controls_present(self):
        html = Path("index.html").read_text("utf8")
        for needle in ("marketplaceDeck", "renderMarketplace",
                       "KILL AUTO", "SCAN BOARD NOW", "POST GIG",
                       "TAKE", "auto-scan", "MYA RUNS THE SHOW"):
            self.assertIn(needle, html)

    def test_panel_auto_line(self):
        state = {"identity_status": "present", "node_id": "hubx",
                 "fingerprint": "HUB-X",
                 "nodeb": {"status": "not_connected"},
                 "nodeb_auto": {"config": {"auto_scan": True}}}
        panel = [p for p in cc.panels(state)
                 if p["id"] == "marketplace"][0]
        self.assertIn("auto-mode off by default",
                      "\n".join(panel["lines"]))


if __name__ == "__main__":
    unittest.main()
