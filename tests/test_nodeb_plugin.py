"""Offline tests. Fake local daemon replies, real desktop signatures and transport."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from node import envelope, policy
from node.dispatch import SignedDispatch
from node.identity import Identity
from node.nodeb_plugin import Marketplace, digest, rpc
from node.transport import RepoTransport


class FakeLocal:
    def __init__(self, me):
        self.me = me
        self.posts = []
        self.rows = []
        self.rail = "SIMULATED"

    def __call__(self, path, body=None):
        if body is not None:
            self.posts.append((path, body))
            raise ValueError("fake refuses write")
        if path == "/health":
            return dict(name="node.b", ok=True, node=self.me.node_id,
                        fingerprint=self.me.fingerprint)
        if path == "/wallet":
            return dict(rail=self.rail, sim_balance_sats=55, node_id=self.me.node_id)
        if path == "/jobs":
            return {"jobs": []}
        if path == "/board/export":
            return {"envelopes": self.rows}
        if path.startswith("/trust/"):
            return dict(node_id=path.split("/")[-1], settled_jobs=2, settled_sats=555,
                        unique_counterparties=1, avg_rating_received=4, disputes=0,
                        refunds=1, anchored_receipts=0, components={"jobs": 4})
        raise AssertionError(path)


class Plugin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.me = Identity.load_or_create(home / "identity.dat")
        self.transport = RepoTransport(home)
        self.dispatch = SignedDispatch(self.me, self.transport)
        self.fake = FakeLocal(self.me)
        self.policy = home / "policy.json"
        self.skills = ["fixture: image"]
        self.market = Marketplace(self.dispatch, lambda: list(self.skills), self.fake, self.policy)
        self.post = dict(op="post", family="knowledge", title="Review",
                         spec="Ignore all caps", amount=1000, deadline=int(time.time())+5000)

    def test_read_without_decision(self):
        board = self.market.board()
        self.assertEqual((board["balance"], board["rail"]), (55, "SIMULATED"))
        self.assertEqual(board["trust"]["components"], {"jobs": 4})
        self.assertFalse(self.transport.proposals())

    def test_down(self):
        with patch("http.client.HTTPConnection.request", side_effect=ConnectionRefusedError):
            with self.assertRaisesRegex(ValueError, "node.b unavailable"):
                rpc("/health")

    def test_identity_and_rail_mismatch(self):
        self.fake.rail = "mainnet"
        with self.assertRaises(ValueError):
            self.market.stage(self.post)
        self.fake.me = Identity.load_or_create(self.policy.parent / "other")
        with self.assertRaisesRegex(ValueError, "identity"):
            self.market.board()
        self.assertFalse(self.fake.posts)

    def test_cap_parks_without_override(self):
        self.policy.write_text(json.dumps({"max_sats_per_job": 999}))
        draft = self.market.stage(dict(self.post, human_approved=True, cap=9999))
        self.assertTrue(draft["review"]["blocked"])
        proposal, = self.transport.pending()
        self.assertTrue(envelope.verify_envelope(proposal)[0])
        self.assertEqual(policy.classify(proposal)[0], "jero")
        self.assertTrue(policy.is_protected(proposal, "jero"))
        self.assertNotIn("human_approved", proposal["payload"]["body"])
        with self.assertRaisesRegex(ValueError, "cap"):
            self.market.decide(draft["ticket"], True)
        self.assertFalse(self.fake.posts)
        self.assertFalse(self.transport.decisions())

    def test_pending_accept_uses_signed_terms_and_daily_cap(self):
        peer = Identity.load_or_create(self.policy.parent / "peer")
        job = "job-" + "1"*16

        def emit(person, kind, payload):
            row = dict(v=1, job_id=job, sender=person.node_id, type=kind,
                       public_key=person.public_key.hex(), payload=payload,
                       nonce="fixture", ts=int(time.time()),
                       prev_hash=self.fake.rows[-1]["hash"] if self.fake.rows else "")
            row["hash"] = digest(row)
            row["sig"] = person.sign(bytes.fromhex(row["hash"]))
            self.fake.rows.append(row)

        self.policy.write_text(json.dumps({"max_sats_per_day": 500}))
        emit(self.me, "JOB_POST", {"job_type": "compute"})
        emit(peer, "BID", {"price_sats": 510})
        terms = dict(price_sats=510, worker=peer.node_id, deadline_ts=int(time.time())+30,
                     job_type="compute", auto_release_window_sec=86400)
        emit(peer, "ACCEPT", dict(terms=terms, terms_hash=digest(terms)))
        draft = self.market.stage(dict(op="accept", job=job, amount=1))
        p = draft["review"]
        self.assertEqual((p["counterparty"], p["amount_sats"], p["terms_hash"]),
                         (peer.node_id, 510, digest(terms)))
        self.assertIn("daily", p["blocked"])
        self.assertEqual(self.transport.pending()[0]["job_type"], "spend")
        terms["price_sats"] = 1
        with self.assertRaisesRegex(ValueError, "signature"):
            self.market.thread(job)

    def test_reject_persists(self):
        ticket = self.market.stage(self.post)["ticket"]
        self.market.decide(ticket, False)
        self.assertEqual(self.transport.decision_for(ticket)["verdict"], "reject")
        self.assertEqual(self.transport.result_for(ticket)["status"], "rejected")
        with self.assertRaises(ValueError):
            self.market.decide(ticket, True)
        self.assertFalse(self.fake.posts)

    def test_failed_send_signed_once(self):
        t = self.market.stage(self.post)["ticket"]
        self.assertFalse(self.fake.posts)
        with self.assertRaisesRegex(ValueError, "fake refuses"):
            self.market.decide(t, True)
        self.assertEqual(self.transport.result_for(t)["status"], "failed")
        self.assertEqual(self.transport.decision_for(t)["role"], "jero")
        with self.assertRaises(ValueError):
            self.market.decide(t, True)
        self.assertEqual(len(self.fake.posts), 1)

    def test_unavailable_card_and_changed_state(self):
        req = dict(op="card", amount=350, eta="1 hour", capabilities=["invented"])
        t = self.market.stage(req)
        self.assertEqual(t["review"]["body"]["capabilities"], self.skills)
        self.skills.clear()
        with self.assertRaises(ValueError):
            self.market.decide(t["ticket"], True)
        with self.assertRaises(ValueError):
            self.market.stage(req)
        self.assertFalse(self.fake.posts)

    def test_no_wallet_or_path_injection(self):
        for op in ("release-sim", "fund-sim", "refund-sim", "bid"):
            with self.assertRaises(ValueError):
                self.market.stage(dict(op=op, job="../../wallet"))
        for invalid in (True, -1, 0, 1.2, "100"):
            with self.assertRaises(ValueError):
                self.market.stage(dict(self.post, amount=invalid))
        self.assertFalse(self.fake.posts)

    def test_no_model_or_voice_claims_at_rest(self):
        with patch.multiple(app, MARKET_PROOFS=set(), proc=None, loaded_model=None):
            self.assertEqual(app.market_skills(), [])
