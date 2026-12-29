"""Local node.b SIM client. No generic RPC, file, wallet or model tool."""
import hashlib
import http.client
import json
import re
import threading
import time

from . import envelope, identity

RAIL = "SIMULATED"
KINDS = {"post": "JOB_POST", "bid": "BID", "counter": "COUNTER",
         "accept": "ACCEPT", "deliver": "DELIVER", "rate": "RATE",
         "card": "CAPABILITY_CARD"}
HUB = r"hub[0-9a-f]{12}"
JOB = r"job-[0-9a-f]{16}"
MAX_BYTES = 2**20
LOCK = threading.Lock()


def require(ok, note="Invalid node.b data. Refresh the board."):
    if not ok:
        raise ValueError(note)


def digest(obj):
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def rpc(path, body=None, *, credential=None):
    # Direct loopback only. No environment proxies, redirects or POST retries.
    conn = http.client.HTTPConnection("127.0.0.1", 8741, timeout=4)
    try:
        headers = {"Content-Type": "application/json"}
        if credential is not None and credential.exists():
            value = credential.read_text("ascii").strip()
            require(re.fullmatch("[0-9a-f]{64}", value), "Invalid daemon credential.")
            headers["Authorization"] = "Bearer " + value
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body).encode(),
                     headers)
        response = conn.getresponse()
        require(response.status == 200, "node.b refused this request. Check state and owner policy.")
        data = response.read(MAX_BYTES + 1)
        require(len(data) <= MAX_BYTES, "node.b response exceeds 1 MiB.")
        result = json.loads(data)
        require(isinstance(result, dict))
        return result
    except (OSError, http.client.HTTPException):
        raise ValueError("node.b unavailable on 127.0.0.1:8741. Start the local daemon."
                         if body is None else
                         "node.b response lost. Check the board before proposing again.") from None
    finally:
        conn.close()


def signed(row):
    fields = ("v", "type", "job_id", "sender", "public_key", "ts",
              "prev_hash", "nonce", "payload")
    h = digest({k: row[k] for k in fields})
    require(row["v"] == 1 and row["hash"] == h and
            identity.node_id_for_public_key(bytes.fromhex(row["public_key"])) == row["sender"]
            and identity.verify(row["public_key"], bytes.fromhex(h), row["sig"]),
            "node.b signature mismatch.")


def sats(n):
    require(type(n) is int and 0 < n <= 2_100_000_000_000_000, "Enter positive whole sats.")
    return n


def field(value, limit=200):
    require(isinstance(value, str) and value.strip() and value.isprintable()
            and len(value) <= limit, "Use printable text within the field limit.")
    require(not re.search(r"(?i)BEGIN .*PRIVATE KEY|gh[pousr]_[a-z0-9]{20,}|"
                          r"(?:secret|password|token|macaroon|api[_-]?key)\s*[:=]|"
                          r"\b[0-9a-f]{64}\b", value), "Remove possible credentials before review.")
    return value


class Marketplace:
    def __init__(self, dispatch, capabilities, request=rpc, policy_file=None):
        self.policy_file = policy_file
        self.dispatch = dispatch
        self.me = dispatch.identity.node_id
        self.capabilities = capabilities
        if request is rpc and policy_file is not None:
            def local(path, body=None):
                return rpc(path, body, credential=policy_file.with_name("daemon.token"))
            self.request = local
        else:
            self.request = request

    def connect(self):
        health = self.request("/health")
        require(health["name"] == "node.b" and health["ok"] is True and
                health["node"] == self.me and
                health["fingerprint"] == self.dispatch.identity.fingerprint,
                "Different node.b identity. Use the desktop cassette.")
        wallet = self.request("/wallet")
        require(wallet["rail"] == RAIL and wallet["node_id"] == self.me
                and type(wallet["sim_balance_sats"]) is int,
                "Only the matching SIMULATED wallet is supported.")
        return wallet["sim_balance_sats"]

    def trust(self, peer):
        require(re.fullmatch(HUB, peer))
        t = self.request("/trust/" + peer)
        require(t["node_id"] == peer)
        return {k: t[k] for k in ("node_id", "settled_jobs", "settled_sats",
                "unique_counterparties", "avg_rating_received", "disputes",
                "refunds", "anchored_receipts", "components")}

    def thread(self, job):
        require(re.fullmatch(JOB, job))
        rows = [e for e in self.request("/board/export")["envelopes"]
                if e["job_id"] == job]
        require(0 < len(rows) <= 100, "Missing or oversized negotiation.")
        prev = ""
        for e in rows:
            signed(e)
            require(e["prev_hash"] == prev, "Negotiation changed or forked.")
            prev = e["hash"]
            if e["type"] == "ESCROW_FUNDED":
                require(e["payload"]["rail"] == RAIL, "Only SIMULATED jobs are supported.")
        require(rows[0]["type"] == "JOB_POST")
        return rows

    def board(self, job="", peer=""):
        balance = self.connect()
        jobs = self.request("/jobs")["jobs"]
        evidence = {}
        for row in self.request("/board/export")["envelopes"]:
            if row["type"] == "ESCROW_FUNDED":
                signed(row)
                require(row["payload"]["rail"] == RAIL, "Mixed board. Use a dedicated SIM daemon.")
                evidence[row["job_id"]] = row["payload"]["payment_hash"]
        listing = [{"job": j["job_id"], "title": j["post"]["title"],
                    "buyer": j["buyer"], "budget": j["post"]["budget_max_sats"],
                    "state": j["state"] if j["state"] != "SETTLED" else
                    "SIM receipt · " + evidence[j["job_id"]]} for j in jobs]
        out = dict(rail=RAIL, balance=balance, me=self.me, jobs=listing,
                   trust=self.trust(peer or self.me), available=self.capabilities())
        out["pending"] = [
            dict(ticket=e["envelope_hash"], op=e["payload"]["op"])
            for e in self.dispatch.transport.pending()
            if isinstance(e.get("payload"), dict) and e["payload"].get("plugin") == "node.b/1"
            and e.get("proposer") == self.me and envelope.verify_envelope(e)[0]]
        if job:
            rows = self.thread(job)
            out["thread"] = [dict(sender=e["sender"], event=e["type"],
                                  **{k: v for k, v in e["payload"].items()
                                     if k in {"price_sats", "eta_sec", "terms", "terms_hash",
                                              "payment_hash", "deliverable_hash", "stars"}})
                             for e in rows]
            out["post"] = rows[0]["payload"]
        return out

    def plan(self, args):
        self.connect()
        a = args["op"]
        require(a in KINDS)
        job, head, peer, agreed = "", "", "public board", ""
        amount = 0
        if a == "card":
            skills = self.capabilities()
            require(skills, "No local capabilities verified. Run a local task first.")
            amount = sats(args["amount"])
            body = dict(capabilities=skills, note=f"SIMULATED · {amount} sats per task · "
                        + field(args["eta"], 60), models=[])
        elif a == "post":
            amount = sats(args["amount"])
            require(args["family"] in ("compute", "knowledge"))
            deadline = args["deadline"]
            require(type(deadline) is int and time.time() < deadline <= time.time()+31536000,
                    "Choose a future deadline within a year.")
            minimum = sats(args.get("minimum", amount))
            require(minimum <= amount, "Minimum exceeds maximum.")
            body = dict(title=field(args["title"]), spec=field(args["spec"], 2000),
                        job_type=args["family"], budget_min=minimum, budget_max=amount,
                        deadline_ts=deadline, deliverable_format="text", acceptance="",
                        auto_release_window_sec=86400)
        else:
            job = args["job"]
            rows = self.thread(job)
            head = rows[-1]["hash"]
            buyer = rows[0]["sender"]
            bids = {e["sender"] for e in rows if e["type"] == "BID"}
            accepts = [e for e in rows if e["type"] == "ACCEPT"]
            if a in ("bid", "counter"):
                require(not accepts and ((a == "bid" and self.me != buyer) or
                        (a == "counter" and (self.me in bids or buyer == self.me))))
                peer = buyer
                if buyer == self.me:
                    require(len(bids) == 1, "Buyer counters are public. Require one bidder.")
                    peer = next(iter(bids))
                amount = sats(args["amount"])
                body = dict(price_sats=amount)
                if a == "bid":
                    body["eta_sec"] = 3600
            else:
                require(accepts, "The other party must sign terms first.")
                terms = accepts[0]["payload"]["terms"]
                agreed = digest(terms)
                worker = terms["worker"]
                require(agreed == accepts[0]["payload"]["terms_hash"]
                        and worker in bids and self.me in (buyer, worker))
                amount = sats(terms["price_sats"])
                peer = worker if buyer == self.me else buyer
                if a == "accept":
                    require(len(accepts) == 1 and accepts[0]["sender"] == peer
                            and terms["deadline_ts"] > time.time(), "No current offer to countersign.")
                    body = {}
                else:
                    require(len(accepts) == 2 and accepts[1]["payload"]["terms_hash"] == agreed)
                    if a == "deliver":
                        require(worker == self.me and rows[-1]["type"] == "ESCROW_FUNDED",
                                "Delivery needs funded SIM escrow and the selected worker.")
                        body = dict(text=field(args["text"], 4000), uri="")
                    else:
                        require(any(e["type"] == "RELEASE" for e in rows)
                                and type(args["stars"]) is int and 1 <= args["stars"] <= 5,
                                "Rate a released job from 1 to 5.")
                        body = dict(stars=args["stars"], tags=[], comment="")
            trust = self.trust(peer)
        plan = dict(plugin="node.b/1", rail=RAIL, op=a, job=job, head=head,
                    amount_sats=amount, counterparty=peer, body=body)
        if job:
            plan.update(buyer=buyer, family=rows[0]["payload"]["job_type"],
                        peer_history={k: trust[k] for k in ("settled_jobs", "settled_sats",
                                      "unique_counterparties", "avg_rating_received", "disputes")})
        elif a == "post":
            plan.update(buyer=self.me, family=body["job_type"])
        plan["blocked"] = self.restriction(plan)
        if agreed:
            plan["terms"] = terms
        plan["terms_hash"] = agreed or digest(plan)
        return plan

    def restriction(self, plan):
        # Same dedicated node.b home as the daemon. Never read wallet state.
        policy = {}
        if self.policy_file and self.policy_file.exists():
            policy = json.loads(self.policy_file.read_bytes())
        if plan["op"] in ("deliver", "rate"):
            return ""
        peer = plan["counterparty"]
        if peer != "public board":
            allowed = policy.get("allow", [])
            if ((allowed and peer not in allowed) or peer in policy.get("deny", [])
                    or peer in policy.get("mute", [])):
                return "Owner policy blocks this peer."
        if plan["op"] == "card":
            return ""
        family = plan["family"]
        types = policy.get("allowed_job_types", [])
        if types and family not in types:
            return "Job type outside owner policy."
        amount = plan["amount_sats"]
        if plan["buyer"] != self.me:
            if amount < policy.get("min_accept_price_sats", 100):
                return "Below owner minimum."
        else:
            if amount > policy.get("max_sats_per_job", 100000):
                return "Above owner job cap."
            spent = 0
            for e in self.request("/board/export")["envelopes"]:
                if e["sender"] == self.me and e["type"] == "ESCROW_FUNDED":
                    signed(e)
                    if e["ts"] > time.time()-86400:
                        spent += sats(e["payload"]["amount_sats"])
            if spent + amount > policy.get("max_sats_per_day", 250000):
                return "Above owner daily cap."
        return ""

    def stage(self, args):
        return self.park(self.plan(args))

    def park(self, plan):
        kind = "spend" if plan["op"] == "accept" else "publish"
        env = envelope.make_envelope(self.dispatch.identity, kind, plan, ttl_seconds=600)
        self.dispatch.transport.put_proposal(env)
        self.dispatch._ledger("proposal", env["envelope_hash"], {"job_type": kind, "via": "node.b"})
        return dict(rail=RAIL, review=plan, ticket=env["envelope_hash"])

    def review(self, ticket):
        d = self.dispatch
        env = next((e for e in d.transport.pending() if e["envelope_hash"] == ticket), None)
        require(env and envelope.verify_envelope(env)[0] and env["proposer"] == self.me
                and env["proposer_public_key"] == d.identity.public_key.hex(),
                "Expired, invalid or finished proposal.")
        p = env["payload"]
        require(p["plugin"] == "node.b/1" and p["rail"] == RAIL and p["op"] in KINDS
                and env["job_type"] == ("spend" if p["op"] == "accept" else "publish"))
        return env

    def decide(self, ticket, approve):
        with LOCK:
            d = self.dispatch
            env = self.review(ticket)
            p = env["payload"]
            require(type(approve) is bool and not d.transport.decision_for(ticket),
                    "Already reviewed. Check the board.")
            if approve:
                require(not p["blocked"], p["blocked"])
            if not approve:
                decision = envelope.make_decision(d.identity, env, "reject", "jero")
                d.transport.put_decision(decision)
                d.transport.put_result(envelope.make_result(d.identity, env, "rejected", "Jero declined"))
                d._ledger("decision", decision["decision_hash"], {"verdict": "reject", "envelope": ticket})
                return dict(rail=RAIL, status="Declined")
            detail, _, _ = d.run(env["job_type"], p, {}, self._submit,
                                 envelope=env, local_owner=True)
            return detail

    def _submit(self, env):
        p = env["payload"]
        op, job, body = p["op"], p["job"], p["body"]
        args = dict(body, op=op, job=job, amount=p["amount_sats"],
                    minimum=body.get("budget_min"), deadline=body.get("deadline_ts"), family=body.get("job_type"))
        if op == "card":
            args["eta"] = body["note"].split(" · ", 2)[2]
        require(self.plan(args) == p, "Terms or local state changed. Review again.")
        require(not p["blocked"], p["blocked"])
        path = {"post": "/jobs/post", "card": "/card"}.get(op, f"/jobs/{job}/{op}")
        row = self.request(path, body)["envelope"]
        signed(row)
        expected = body
        if op == "accept":
            expected = {"terms_hash": p["terms_hash"]}
        elif op == "deliver":
            data = body["text"].encode()
            expected = dict(deliverable_hash=hashlib.sha256(data).hexdigest(),
                            size_bytes=len(data), uri="")
        elif op == "post":
            expected = dict(body)
            for k in ("budget_min", "budget_max"):
                expected[k+"_sats"] = expected.pop(k)
        require(row["sender"] == self.me and row["type"] == KINDS[op]
                and row["payload"] == expected and row["prev_hash"] == p["head"]
                and (not job or row["job_id"] == job),
                "Unexpected signed response. Inspect the board before retrying.")
        return dict(rail=RAIL, status="Signed " + row["type"], job=row["job_id"],
                    record_hash=row["hash"])
