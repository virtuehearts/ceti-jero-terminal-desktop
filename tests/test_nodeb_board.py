"""CETI board: posting costs sats, Treasury, SysOp approvals."""

import tempfile
import unittest
from pathlib import Path

from node import nodeb_board as board


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "board.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_seed_labelled_simulation(self):
        view = board.board_state(self.path, "JERO")
        self.assertIn("SIMULATION", view["label"])
        self.assertEqual(view["treasury"], "router.darknet.ca")
        self.assertTrue(all(t["sim"] or t["author"] == "Mya"
                            for t in view["threads"]))
        self.assertTrue(any(r["author"] == "Mya"
                            for t in view["threads"]
                            for r in t["replies"]))

    def test_post_costs_sats_to_treasury(self):
        before = board.board_state(self.path)
        out = board.post_thread(self.path, "hello board",
                                ">first post", author="SysOp JERO")
        self.assertFalse(out["parked"])
        self.assertEqual(out["cost_sats"], 100)
        after = out["board"]
        self.assertEqual(after["purse_sats"],
                         before["purse_sats"] - 100)
        self.assertEqual(after["treasury_sats"], 100)
        self.assertEqual(after["fees_collected_sats"], 100)

    def test_job_thread_and_media_premium_mya_replies(self):
        out = board.post_thread(
            self.path, "video gig", ">need a loop", kind="job",
            job_type="video", budget_sats=9000,
            media="assets/video/portrait-standing-loop.webm",
            author="SysOp JERO")
        self.assertEqual(out["cost_sats"], 300)  # 250 + 50 media
        self.assertIsNotNone(out["mya_reply"])
        self.assertIn("bid 9,000 sats", out["mya_reply"]["body"])
        # Mya reply fee also to Treasury
        self.assertEqual(out["board"]["treasury_sats"], 310)

    def test_reply_and_bump_costs_and_ordering(self):
        first = board.board_state(self.path)["threads"][0]
        out = board.reply_thread(self.path, 107, ">>107\n>on it")
        self.assertEqual(out["cost_sats"], 10)
        self.assertEqual(out["board"]["threads"][0]["no"], 107)
        out = board.bump_thread(self.path, 106)
        self.assertEqual(out["cost_sats"], 25)
        self.assertEqual(out["board"]["threads"][0]["no"], 106)
        self.assertNotEqual(first["no"], 106)

    def test_above_cap_parks_then_sysop_approves(self):
        out = board.post_thread(self.path, "big job", ">work",
                                kind="job", budget_sats=9000,
                                cap=100, author="SysOp JERO")
        self.assertTrue(out["parked"])
        self.assertEqual(out["board"]["treasury_sats"], 0)
        pending = out["board"]["pending"]
        self.assertEqual(len(pending), 1)
        approved = board.approve_pending(
            self.path, pending[0]["record_hash"], "JERO")
        self.assertIn("Approved, SysOp JERO", approved["detail"])
        self.assertGreaterEqual(
            approved["board"]["treasury_sats"], 250)
        self.assertEqual(approved["board"]["pending"], [])

    def test_reject_spends_nothing(self):
        out = board.post_thread(self.path, "big", ">x", kind="job",
                                cap=10)
        rejected = board.reject_pending(
            self.path, out["board"]["pending"][0]["record_hash"])
        self.assertTrue(rejected["ok"])
        self.assertEqual(rejected["board"]["treasury_sats"], 0)

    def test_live_readiness_mainnet_locked_audit(self):
        self.assertFalse(board.live_spend_allowed("mainnet"))
        self.assertFalse(board.live_spend_allowed("signet"))
        cfg = board.TREASURY_CONFIG
        self.assertEqual(cfg["treasury_host"], "router.darknet.ca")
        self.assertTrue(cfg["mainnet_locked"])
        self.assertFalse(cfg["live_enabled"])
        self.assertTrue(cfg["caps"]["per_spend_sysop_approval"])
        board.post_thread(self.path, "audit me", ">x")
        view = board.board_state(self.path)
        self.assertEqual(len(view["audit_tail"]), 1)
        self.assertEqual(view["audit_tail"][0]["rail"], "SIMULATED")
        self.assertEqual(view["treasury_config"]["rail"],
                         "SIMULATED")

    def test_portrait_full_body_placement(self):
        html = (Path(__file__).resolve().parent.parent
                / "index.html").read_text("utf-8")
        # Full body on hero stage, contain (never cropped)
        self.assertIn('id="ccPortrait"', html)
        self.assertIn("assets/portrait/mya-standing.webp", html)
        self.assertIn(".cc-hero .cc-portrait { width:240px; "
                      "height:360px; object-fit:contain;", html)
        # Head loop/avatar in presence rail, contain
        self.assertIn('id="ccMyaHead"', html)
        self.assertIn("assets/heads/mya-neutral.webp", html)
        self.assertIn("object-fit:contain; background:#0a1a22;",
                      html)
        self.assertIn("BOARD // NODE.B", html)
        self.assertIn("router.darknet.ca", html)


if __name__ == "__main__":
    unittest.main()
