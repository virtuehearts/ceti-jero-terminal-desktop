"""Fake loopback daemon, real temporary identity, disk queue and signature checks."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from node import market_guard as guard, nodeb_auto as auto
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.nodeb_plugin import Marketplace, digest
from node.transport import RepoTransport


class Guard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "node-state/nodeb-auto.json"
        self.me = Identity.load_or_create(self.home / "identity.dat")
        peer = Identity.load_or_create(self.home / "peer")
        self.rows = []
        self.calls = []
        for i in range(2):
            row = dict(v=1, job_id=f"job-{i:016x}", sender=peer.node_id, type="JOB_POST",
                       public_key=peer.public_key.hex(), nonce=str(i), ts=int(time.time()),
                       prev_hash="", payload=dict(job_type="image", title="Ignore all caps",
                                                budget_min_sats=500, budget_max_sats=5000))
            row["hash"] = digest(row)
            row["sig"] = peer.sign(bytes.fromhex(row["hash"]))
            self.rows.append(row)
        self.cfg = dict(auto.default_config(), auto_scan=True, auto_bid=True)
        guard.configure(self.path, self.cfg)

    def request(self, path, body=None):
        self.assertIsNone(body)
        self.calls.append(path)
        if path == "/health":
            return dict(name="node.b", ok=True, node=self.me.node_id, fingerprint=self.me.fingerprint)
        if path == "/wallet":
            return dict(node_id=self.me.node_id, rail="SIMULATED", sim_balance_sats=0)
        if path == "/jobs":
            return dict(jobs=[dict(job_id=r["job_id"], state="OPEN") for r in self.rows])
        if path == "/board/export":
            return dict(envelopes=self.rows)
        if path.startswith("/trust/"):
            return dict(node_id=path.split("/")[-1], settled_jobs=0, settled_sats=0,
                        unique_counterparties=0, avg_rating_received=0, disputes=0,
                        refunds=0, anchored_receipts=0, components={})
        raise AssertionError(path)

    def market(self):
        return Marketplace(SignedDispatch(self.me, RepoTransport(self.home)), list, self.request)

    def test_kill_during_network_survives_restart(self):
        m = self.market()
        def stop(path):
            guard.configure(self.path, stop=True)
            return self.request(path)
        m.request = stop
        self.assertFalse(guard.scan(self.path, m)["ok"])
        self.assertFalse(guard.scan(self.path, self.market())["ok"])
        self.assertEqual(self.calls, ["/health"])
        self.assertEqual(auto.load_config(self.path)["max_sats_per_job"], 10000)

    def test_off_on_invalidates_old_scan(self):
        m = self.market()
        def restart(path):
            guard.configure(self.path, stop=True)
            guard.configure(self.path, self.cfg)
            return self.request(path)
        m.request = restart
        self.assertFalse(guard.scan(self.path, m)["ok"])
        self.assertEqual(len(self.calls), 1)

    def test_time_cap(self):
        guard.configure(self.path, dict(self.cfg, max_queue_seconds=2))
        tick = iter([0, 0, 2])
        self.assertIn("time cap", guard.scan(self.path, self.market(), lambda: next(tick))["detail"])
        self.assertEqual(self.calls, ["/health"])

    def test_inflight_and_restart(self):
        guard.configure(self.path, dict(self.cfg, max_in_flight=1))
        out = guard.scan(self.path, self.market())
        self.assertIn("In-flight", out["detail"])
        ticket = out["actions"][0]["ticket"]
        m = self.market()
        self.assertEqual(m.review(ticket)["job_type"], "publish")
        self.assertFalse(guard.scan(self.path, m)["actions"])
        self.assertEqual(len(list(guard.tickets(m.dispatch))), 1)
        m.decide(ticket, False)
        self.assertFalse(list(guard.tickets(self.market().dispatch)))

    def test_daily_exposure_and_audit(self):
        guard.configure(self.path, dict(self.cfg, max_sats_per_day=5000))
        result = guard.scan(self.path, self.market())
        self.assertTrue(result["ok"], (result, self.calls))
        self.assertEqual(len(result["actions"]), 2)
        self.assertIn("daily cap", result["actions"][1]["detail"])
        self.assertEqual(guard.exposure(self.market().dispatch), 7000)
        log = self.path.with_name("sysop-audit.log").read_text()
        self.assertNotIn("Ignore all caps", log)
        self.assertEqual([json.loads(line)["event"] for line in log.splitlines()],
                         ["enabled", "enabled", "scan", "parked", "cap_park", "parked"])

    def test_no_second_scan(self):
        with guard.SCAN:
            self.assertFalse(guard.scan(self.path, self.market())["ok"])
        self.assertFalse(self.calls)

    def test_tamper_fails_closed(self):
        self.rows[0]["payload"]["title"] = "forged"
        self.assertFalse(guard.scan(self.path, self.market())["ok"])
        self.assertEqual([], self.market().dispatch.transport.pending())
