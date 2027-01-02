"""Unified signed dispatch (0.9.2, Astra #1).

Desktop and background-worker jobs used to call app.render /
app.kaggle / chamber / research directly, while the signed node
layer sat beside them with dry handlers. A signed proposal and an
actual desktop job could exist independently.

SignedDispatch is the bridge: every consequential desktop/worker
execution goes through one path —

  proposal (signed envelope, persisted)
  -> policy classification
  -> trusted denial honored (any tier)
  -> approval: auto tier, a trusted signed decision, or explicit
     local-owner action in the desktop UI (recorded as a signed
     jero decision with reason "local owner ...")
  -> handler claimed before execution (existing terminal result refuses)
  -> signed result + ledger entry

Handlers are injected by the app (real render/kaggle/vm/research);
this module owns the trust record, never the work itself.
"""

from . import envelope as envelope_mod
from . import policy as policy_mod, cloud_budget
import sqlite3
from .recovery import claim, ReviewRequired


class DispatchRefused(Exception):
    pass


class SignedDispatch:
    def __init__(self, identity, transport, policy=None, ledger=None, cloud_folder=None):
        self.identity = identity
        self.transport = transport
        self.policy = policy or policy_mod.DEFAULT_POLICY
        self.ledger = ledger
        self.cloud_folder = cloud_folder

    def _ledger(self, kind, ref, detail):
        if self.ledger is not None:
            self.ledger.append(kind, ref, detail)

    def run(self, job_type, payload, cost, handler, *,
            local_owner=False, envelope=None, now=None, queue_decision=None,
            remote_keys=()):
        """Execute handler(envelope) -> detail dict under signed record.

        Returns (handler_detail, envelope, result). Raises
        DispatchRefused before the handler runs when approval is
        missing or a trusted denial exists; handler exceptions are
        recorded as a signed failed result and re-raised.
        """
        if envelope is None:
            envelope = envelope_mod.make_envelope(
                self.identity, job_type, payload, cost=cost, now=now)
            self.transport.put_proposal(envelope)
            self._ledger("proposal", envelope["envelope_hash"],
                         {"job_type": job_type, "via": "dispatch"})
        else:
            ok, problems = envelope_mod.verify_envelope(envelope, now=now)
            if not ok:
                raise DispatchRefused(
                    "envelope invalid: " + "; ".join(problems))
        if (envelope["proposer_public_key"] != self.identity.public_key.hex()
                and envelope["proposer_public_key"] not in remote_keys):
            raise DispatchRefused("Wrong node for local dispatch")
        if envelope["job_type"] != job_type:
            raise DispatchRefused("Handler kind does not match signed proposal")
        existing = next((r for r in self.transport.results()
                         if r.get("envelope_hash") == envelope["envelope_hash"]
                         and r.get("status") in ("done", "failed", "rejected")
                         and not (r.get("detail") or {}).get("dry_run")), None)
        if existing and existing.get("status") in ("done", "failed",
                                                   "rejected"):
            raise DispatchRefused(
                f"already {existing['status']}; refusing duplicate "
                "execution")
        tier, reasons = policy_mod.classify(envelope, self.policy)
        if job_type == "cloud_inference":
            route = envelope["payload"]
            budget = envelope["cost"]
            tokens = budget.get("estimated_tokens")
            free = budget.get("free_tier") is True
            if (not route.get("provider") or not route.get("model")
                    or type(tokens) is not int or tokens < 1
                    or (free and not policy_mod.is_free_route(route["provider"], route["model"]))):
                raise DispatchRefused("Unverified cloud route or missing token budget")
            if not free and not (local_owner and route.get("request_hash")
                                 and type(route.get("max_tokens")) is int
                                 and 0 < route["max_tokens"] <= tokens):
                raise DispatchRefused("Paid request requires local consent and a bound output limit")
        decisions = [d for d in self.transport.decisions()
                     if d.get("envelope_hash") == envelope["envelope_hash"]]
        for decision in decisions:
            ok, _ = envelope_mod.verify_decision(decision, envelope, now=now)
            if ok and policy_mod.denial_satisfies(decision, self.policy):
                result = envelope_mod.make_result(
                    self.identity, envelope, "rejected",
                    f"{job_type} rejected by trusted approver",
                    {"tier": tier, "policy_reasons": reasons}, now=now)
                self.transport.put_result(result)
                self._ledger("result", result["result_hash"],
                             {"envelope": envelope["envelope_hash"],
                              "status": "rejected"})
                raise DispatchRefused(
                    "rejected by trusted approver "
                    f"{decision.get('approver')}")
        approved = tier == "auto" or any(
            envelope_mod.verify_decision(d, envelope, now=now)[0]
            and policy_mod.decision_satisfies(d, tier, self.policy)
            for d in decisions)
        if (queue_decision and envelope["job_type"] == job_type
                and queue_decision in decisions
                and queue_decision.get("approver_public_key") == self.identity.public_key.hex()
                and queue_decision.get("role") in ("jero", "mya")
                and queue_decision.get("verdict") == "approve"
                and envelope_mod.verify_decision(queue_decision, envelope, now=now)[0]
                and policy_mod.TIER_RANK.get(queue_decision.get("role"), -1)
                >= policy_mod.TIER_RANK[tier]):
            # Saved local-owner queue approval (VM action or pending
            # owner review, 0.10). Signed + tier-satisfying or no.
            approved = True
        if not approved and local_owner:
            # Explicit action in the local desktop UI by the owner:
            # recorded, signed, never silent.
            decision = envelope_mod.make_decision(
                self.identity, envelope, "approve", "jero",
                reason="local owner action in desktop UI", now=now)
            self.transport.put_decision(decision)
            self._ledger("decision", decision["decision_hash"],
                         {"envelope": envelope["envelope_hash"],
                          "verdict": "approve", "role": "jero",
                          "source": "local-owner"})
            approved = True
        if not approved:
            raise DispatchRefused(
                f"{tier}-tier job has no trusted approval; left pending")
        try:
            claim(self.transport.root, envelope)
        except ReviewRequired as exc:
            raise DispatchRefused(str(exc)) from exc
        # Inside the claim fence, re-check what could have landed
        # between the approval scan and the claim (Neon trust-core):
        # a trusted veto or terminal result now wins, recorded.
        existing = next((r for r in self.transport.results()
                         if r.get("envelope_hash") == envelope["envelope_hash"]
                         and r.get("status") in ("done", "failed", "rejected")
                         and not (r.get("detail") or {}).get("dry_run")), None)
        if existing and existing.get("status") in ("done", "failed",
                                                   "rejected"):
            raise DispatchRefused(
                f"already {existing['status']}; refusing duplicate "
                "execution")
        for decision in self.transport.decisions():
            if decision.get("envelope_hash") != envelope["envelope_hash"]:
                continue
            ok, _ = envelope_mod.verify_decision(decision, envelope,
                                                 now=now)
            if ok and policy_mod.denial_satisfies(decision, self.policy):
                result = envelope_mod.make_result(
                    self.identity, envelope, "rejected",
                    f"{job_type} rejected by trusted approver",
                    {"tier": tier, "policy_reasons": reasons}, now=now)
                self.transport.put_result(result)
                self._ledger("result", result["result_hash"],
                             {"envelope": envelope["envelope_hash"],
                              "status": "rejected"})
                raise DispatchRefused(
                    "rejected by trusted approver "
                    f"{decision.get('approver')}")
        ok, problems = envelope_mod.verify_envelope(envelope, now=now)
        if not ok:
            result = envelope_mod.make_result(
                self.identity, envelope, "failed",
                f"{job_type} refused inside claim fence",
                {"tier": tier, "policy_reasons": reasons,
                 "error": "; ".join(problems)[:300]}, now=now)
            self.transport.put_result(result)
            raise DispatchRefused(
                "envelope invalid inside claim fence: "
                + "; ".join(problems))
        try:
            reservation = None
            if job_type == "cloud_inference" and not free:
                try:
                    folder = self.cloud_folder or self.transport.root / "runtime" / "vault"
                    reservation = cloud_budget.reserve(folder, envelope)
                except ValueError as exc:
                    raise DispatchRefused(str(exc)) from exc
                except sqlite3.Error as exc:
                    raise DispatchRefused("Cloud parked. Check local charge history.") from exc
            detail = handler(envelope) or {}
            if reservation:
                try:
                    cloud_budget.settle(folder, reservation, detail)
                except (ValueError, sqlite3.Error) as exc:
                    raise DispatchRefused("Cloud parked. Reconcile provider usage and charge history.") from exc
        except Exception as exc:
            result = envelope_mod.make_result(
                self.identity, envelope, "failed",
                f"{job_type} failed: {exc}"[:300],
                {"tier": tier, "policy_reasons": reasons,
                 "error": str(exc)[:300]}, now=now)
            self.transport.put_result(result)
            self._ledger("result", result["result_hash"],
                         {"envelope": envelope["envelope_hash"],
                          "status": "failed"})
            raise
        # Result detail must be JSON-safe and secret-free: keep only
        # scalar summary fields the handler marks safe.
        safe_detail = {k: v for k, v in detail.items()
                       if isinstance(v, (str, int, float, bool))
                       and k not in ("src", "token", "key")}
        safe_detail.update({"tier": tier, "policy_reasons": reasons})
        result = envelope_mod.make_result(
            self.identity, envelope, "done",
            f"{job_type} complete", safe_detail, now=now)
        self.transport.put_result(result)
        self._ledger("result", result["result_hash"],
                     {"envelope": envelope["envelope_hash"],
                      "status": "done", "tier": tier})
        return detail, envelope, result
