"""Optional local SIM integration. Run with node.b on PYTHONPATH, port 8741 free."""
import tempfile
import threading
import time
from pathlib import Path

from nodeb.identity import Identity as External
from nodeb.node import Node
from nodeb.server import make_server

from node.dispatch import SignedDispatch
from node.identity import Identity
from node.nodeb_plugin import Marketplace
from node.transport import RepoTransport


def run(home, capture=None):
    path = home / "identity.dat"
    me = Identity.load_or_create(path)
    node = Node(External.load(path))
    assert me.node_id == node.node_id and me.fingerprint == node.identity.fingerprint
    assert me.sign(b"interoperability") == node.identity.sign(b"interoperability")
    peer = Node(External.generate(), board=node.board, ledger=node.ledger)
    node.ledger.fund_account(peer.node_id, 5000)
    server = make_server(node, port=8741)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dispatch = SignedDispatch(me, RepoTransport(home))
    if hasattr(server, "auth_token"):
        (home / "daemon.token").write_text(server.auth_token, encoding="ascii")
    m = Marketplace(dispatch, lambda: ["fixture: text review"], policy_file=home / "policy.json")

    def approved(op, **args):
        draft = m.stage(dict(op=op, **args))
        assert not dispatch.transport.decision_for(draft["ticket"])
        result = m.decide(draft["ticket"], True)
        assert result["rail"] == "SIMULATED"
        print(result["status"])
        return result["job"]

    try:
        deadline = int(time.time()) + 86400
        approved("card", amount=750, eta="2 hours")
        approved("post", title="Review a Python pull request", spec="Return a review memo",
                 family="knowledge", amount=1200, deadline=deadline)
        j = peer.post_job("Render a terminal portrait", "One 512 × 512 image, local render.",
                          "compute", 500, 1500, deadline)["job_id"]
        approved("bid", job=j, amount=900)
        peer.sync_board()
        peer.counter(j, 800)
        approved("counter", job=j, amount=850)
        peer.sync_board()
        peer.accept(j, worker=me.node_id)
        approved("accept", job=j)
        peer.sync_board()
        peer.fund_escrow_sim(j)
        approved("deliver", job=j, text="SIM delivery fixture")
        peer.sync_board()
        peer.accept_delivery(j)
        peer.release_sim(j)
        approved("rate", job=j, stars=5)
        view = m.board(j)
        assert view["balance"] == 850 and view["trust"]["settled_jobs"] == 1
        assert m.trust(peer.node_id)["settled_sats"] == 850
        print("SIMULATED only · 850 sats · 1 job · both trust views checked")
        if capture:
            capture(home, peer, dispatch)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
