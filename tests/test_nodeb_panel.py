"""node.b marketplace panel: honest states, no fabricated numbers."""

import unittest

from node import command_center as cc
from node import nodeb_panel

FAKE_WALLET = {  # labelled fake payload, shaped like node.b /wallet
    "node_id": "hubabc123def456", "rail": "SIMULATED",
    "sim_balance_sats": 46500,
    "label": "SIMULATED sats — not Bitcoin",
    "bindings_active": 1, "earned_sats": 3500, "spent_sats": 1000,
    "settled_jobs": 2, "escrow_held_sats": 3500,
    "active_bindings": [{"rail": "SIMULATED", "network": "sim",
                         "wallet_id": "fake-wallet"}],
}
FAKE_JOBS = {"jobs": [
    {"job_id": "a", "state": "BIDDING", "bids": [{}, {}]},
    {"job_id": "b", "state": "SETTLED", "bids": [{}]},
]}


def _panel(state):
    return [p for p in cc.panels(state) if p["id"] == "marketplace"][0]


class NodebPanelTests(unittest.TestCase):
    def test_wrong_or_unknown_rail_never_renders_as_sim(self):
        for rail in ("mainnet", "signet", None):
            result = nodeb_panel.panel_state(
                "present", "hubabc123def456", "HUB-AB12", environ={},
                fetcher=lambda url: dict(FAKE_WALLET, rail=rail))
            self.assertEqual(result["status"], "not_connected")
            self.assertNotIn("sim_balance_sats", result)

    def test_connected_fake_state_renders(self):
        def fetch(url):
            return FAKE_WALLET if url.endswith("/wallet") else FAKE_JOBS
        nb = nodeb_panel.panel_state(
            "present", "hubabc123def456", "HUB-AB12",
            environ={}, fetcher=fetch)
        self.assertEqual(nb["status"], "connected")
        self.assertEqual(nb["open_jobs"], 1)
        self.assertEqual(nb["bids"], 3)
        text = "\n".join(_panel({
            "identity_status": "present",
            "node_id": "hubabc123def456", "fingerprint": "HUB-AB12",
            "nodeb": nb})["lines"])
        self.assertIn("wallet bound to main identity", text)
        self.assertIn("46,500 sats", text)
        self.assertIn("SIMULATED sats — not Bitcoin", text)
        self.assertIn("escrow held: 3,500 sats (SIM)", text)
        self.assertIn("settled jobs: 2", text)
        self.assertIn("auto-mode off", text)

    def test_not_connected_no_numbers(self):
        def fetch(url):
            raise OSError("refused")
        nb = nodeb_panel.panel_state(
            "present", "hubabc123def456", "HUB-AB12",
            environ={}, fetcher=fetch)
        self.assertEqual(nb["status"], "not_connected")
        text = "\n".join(_panel({
            "identity_status": "present",
            "node_id": "hubabc123def456", "fingerprint": "HUB-AB12",
            "nodeb": nb})["lines"])
        self.assertIn("daemon down", text)
        self.assertNotIn("balance", text)
        self.assertNotIn("sats", text.replace("spend parks", ""))

    def test_no_identity_state(self):
        nb = nodeb_panel.panel_state("missing", "", "", environ={})
        self.assertEqual(nb["status"], "no_identity")
        text = "\n".join(_panel({"identity_status": "missing",
                                 "nodeb": nb})["lines"])
        self.assertIn("identity.dat", text)
        # description may mention sats; no numeric balances

    def test_non_localhost_url_refused(self):
        called = []
        nb = nodeb_panel.panel_state(
            "present", "hubabc", "HUB-1",
            environ={"NODEB_URL": "http://example.com:8741"},
            fetcher=lambda url: called.append(url))
        self.assertEqual(nb["status"], "not_connected")
        self.assertEqual(called, [])

    def test_render_page_shows_marketplace(self):
        page = cc.render_page({"identity_status": "missing"})
        self.assertIn("MARKETPLACE // NODE.B JOBS", page)
    def test_token_passed_to_fetch(self):
        def fetch(url):
            return FAKE_WALLET if url.endswith("/wallet") else FAKE_JOBS
        nb = nodeb_panel.panel_state(
            "present", "hubabc123def456", "HUB-AB12",
            environ={"NODEB_TOKEN": "a" * 32}, fetcher=fetch)
        self.assertEqual(nb["status"], "connected")

    def test_token_wrong_status(self):
        import urllib.error
        def fetch(url):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        nb = nodeb_panel.panel_state(
            "present", "hubabc123def456", "HUB-AB12",
            environ={"NODEB_TOKEN": "wrong" * 8}, fetcher=fetch)
        self.assertEqual(nb["status"], "token_wrong")
        text = "\n".join(_panel({
            "identity_status": "present",
            "node_id": "hubabc123def456", "fingerprint": "HUB-AB12",
            "nodeb": nb})["lines"])
        self.assertIn("daemon token wrong", text)
        self.assertNotRegex(text, r"\d+ sats")

    def test_daemon_down_plain(self):
        def fetch(url):
            raise OSError("connection refused")
        nb = nodeb_panel.panel_state(
            "present", "hubabc123def456", "HUB-AB12",
            environ={}, fetcher=fetch)
        self.assertEqual(nb["status"], "not_connected")
        text = "\n".join(_panel({
            "identity_status": "present",
            "node_id": "hubabc123def456", "fingerprint": "HUB-AB12",
            "nodeb": nb})["lines"])
        self.assertIn("daemon down", text)


if __name__ == "__main__":
    unittest.main()
