"""Executor: allowlist dispatch behind the approval checks.

Refuses unsigned, expired, replayed, wrong-tier, untrusted-approver,
dependency-blocked, and provider-switching jobs. Dry-run is the
default: handlers describe what they would call in the desktop app
(app.render / app.kaggle / the online routes) without calling it.
Real wiring is a later, separately approved step; in particular this
pass never launches a real Kaggle job or a live cloud call.
"""

import json
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod


class Refused(Exception):
    pass


class SeenNonces:
    """Replay protection: proposer+nonce pairs already executed."""

    def __init__(self, path):
        self.path = Path(path)
        self._seen = set()
        if self.path.exists():
            self._seen = set(json.loads(self.path.read_text("utf-8")))

    def check_and_mark(self, envelope):
        key = f"{envelope['proposer']}:{envelope['nonce']}"
        if key in self._seen:
            raise Refused("replayed envelope (nonce already executed)")
        self._seen.add(key)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sorted(self._seen)), "utf-8")


# Handler interfaces. Each returns a result detail dict. Dry-run
# handlers only describe the intended app call.
def _dry_render(envelope):
    return {"dry_run": True, "would_call": "app.render",
            "images": envelope["payload"].get("images")}


def _dry_kaggle(envelope):
    return {"dry_run": True, "would_call": "app.kaggle",
            "kernel": envelope["payload"].get("kernel"),
            "note": "no real Kaggle launch in node layer v1"}


def _dry_cloud(envelope):
    payload = envelope["payload"]
    return {"dry_run": True, "would_call": "online route",
            "provider": payload["provider"], "model": payload["model"],
            "note": "no live API call in node layer v1; key stays local"}


def _dry_research(envelope):
    return {"dry_run": True, "would_call": "app.research",
            "topic": envelope["payload"].get("topic")}


def _dry_schedule(envelope):
    return {"dry_run": True, "would_call": "station schedule",
            "action": envelope["payload"].get("action")}


def _dry_worker(envelope):
    payload = envelope["payload"]
    return {"dry_run": True, "would_call": "qemu worker guest",
            "task": payload.get("task"), "vcpus": payload.get("vcpus", 1),
            "ram_mb": payload.get("ram_mb", 2048),
            "time_budget_minutes": payload.get("time_budget_minutes"),
            "model": payload.get("model", "heretic"),
            "note": "guest image + live browsing are laptop checklist items"}


DEFAULT_HANDLERS = {
    "render_batch": _dry_render,
    "kaggle_launch": _dry_kaggle,
    "cloud_inference": _dry_cloud,
    "research": _dry_research,
    "schedule": _dry_schedule,
    "qemu_worker": _dry_worker,
    # publish / spend / destructive / custom have no handler in v1:
    # even with a Jero decision they need a wired handler first.
}


class Executor:
    def __init__(self, identity, transport, policy=None, handlers=None,
                 seen_path=None, ledger=None, dry_run=True):
        self.identity = identity
        self.transport = transport
        self.policy = policy or policy_mod.DEFAULT_POLICY
        self.handlers = dict(DEFAULT_HANDLERS if handlers is None else handlers)
        self.seen = SeenNonces(seen_path) if seen_path else None
        self.ledger = ledger
        self.dry_run = dry_run

    def check(self, envelope, decision=None, now=None):
        """Validate everything; return (tier, reasons) or raise Refused."""
        ok, problems = envelope_mod.verify_envelope(envelope, now=now)
        if not ok:
            raise Refused("envelope invalid: " + "; ".join(problems))
        tier, reasons = policy_mod.classify(envelope, self.policy)
        if envelope["job_type"] not in self.handlers:
            raise Refused(f"no handler wired for {envelope['job_type']}")
        # Trusted denial stops every tier, including auto (Astra #3).
        if decision is not None and decision.get("verdict") == "reject":
            ok, problems = envelope_mod.verify_decision(decision, envelope)
            if ok and policy_mod.denial_satisfies(decision, self.policy):
                raise Refused("rejected by trusted approver "
                              f"{decision.get('approver')}")
            if tier == "auto":
                reasons.append("untrusted rejection ignored")
                decision = None
        # Unverified free-cloud claim never dispatches (Astra #10):
        # checked BEFORE the handler runs, not after.
        if envelope["job_type"] == "cloud_inference":
            payload, cost = envelope["payload"], envelope.get("cost") or {}
            if cost.get("free_tier") and not policy_mod.is_free_route(
                    payload.get("provider"), payload.get("model", "")):
                raise Refused(
                    f"cloud route {payload.get('provider')}/"
                    f"{payload.get('model')} is not a verified free "
                    "route; refusing before dispatch")
            if not cost.get("free_tier") and not cost.get("max_spend_usd"):
                raise Refused("cloud job needs a verified free route or "
                              "an explicit max_spend_usd budget")
        if tier != "auto":
            if decision is None:
                raise Refused(f"{tier}-tier job has no decision")
            ok, problems = envelope_mod.verify_decision(decision, envelope)
            if not ok:
                raise Refused("decision invalid: " + "; ".join(problems))
            if decision["verdict"] != "approve":
                raise Refused("decision is a rejection")
            if not policy_mod.decision_satisfies(decision, tier, self.policy):
                raise Refused(
                    f"approver {decision.get('approver')} not trusted for "
                    f"{tier} tier (fail closed; check trusted_approvers)"
                )
        for dep in envelope.get("depends_on", []):
            result = self.transport.result_for(dep) if self.transport else None
            # A dry-run receipt never fulfills a live dependency (#4).
            if (not result or result.get("status") != "done"
                    or (result.get("detail") or {}).get("dry_run")):
                raise Refused(f"dependency {dep[:12]}... not done")
        return tier, reasons

    def execute(self, envelope, decision=None, now=None, handler_override=None):
        tier, reasons = self.check(envelope, decision, now=now)
        handler = handler_override or self.handlers[envelope["job_type"]]
        if not self.dry_run and handler not in DEFAULT_HANDLERS.values():
            if self.transport is not None:
                from .recovery import claim, ReviewRequired
                ref = envelope["envelope_hash"]
                for prior in self.transport.results():
                    if (prior.get("envelope_hash") == ref
                            and prior.get("status") in ("done", "failed", "rejected")
                            and not prior.get("detail", {}).get("dry_run")):
                        raise Refused("replayed envelope (terminal result)")
                for veto in self.transport.decisions():
                    if (veto.get("envelope_hash") == ref
                            and policy_mod.denial_satisfies(veto, self.policy)
                            and envelope_mod.verify_decision(veto, envelope)[0]):
                        raise Refused("rejected by trusted approver")
                try:
                    claim(self.transport.root, envelope)
                except ReviewRequired as exc:
                    raise Refused(str(exc)) from exc
            if self.seen is not None:
                self.seen.check_and_mark(envelope)
        detail = handler(envelope)
        if not self.dry_run and isinstance(detail, dict) \
                and detail.get("dry_run"):
            # Live poll with only dry handlers wired: refuse plainly,
            # leave the job pending (Astra #1/#4).
            raise Refused(
                f"no live handler wired for {envelope['job_type']} "
                "(dry-run interface only); job left pending")
        # Provider-switch refusal: a cloud handler must report the exact
        # provider+model from the signed envelope. No silent fallback.
        if envelope["job_type"] == "cloud_inference" and isinstance(detail, dict):
            payload = envelope["payload"]
            if detail.get("provider") not in (None, payload["provider"]) or \
                    detail.get("model") not in (None, payload["model"]):
                raise Refused(
                    "cloud handler switched provider/model; "
                    "the signed envelope names the route, no fallback"
                )
        detail = dict(detail or {})
        detail["tier"] = tier
        detail["policy_reasons"] = reasons
        detail["dry_run"] = bool(self.dry_run or detail.get("dry_run"))
        result = envelope_mod.make_result(
            self.identity, envelope,
            "dry-run" if detail["dry_run"] else "done",
            f"{envelope['job_type']} {'dry-run preview' if detail['dry_run'] else 'complete'}",
            detail, now=now,
        )
        if self.dry_run:
            # Preview isolation (Astra #4): no result, no ledger, no
            # nonce consumption — the real job stays executable once.
            return result
        if self.transport is not None:
            self.transport.put_result(result)
        if self.ledger is not None:
            self.ledger.append("result", result["result_hash"],
                               {"envelope": envelope["envelope_hash"], "tier": tier})
        return result

    def poll_once(self, now=None):
        """One pass over pending proposals. Returns list of outcomes."""
        outcomes = []
        for envelope in self.transport.pending():
            decision = self.transport.decision_for(envelope["envelope_hash"])
            try:
                result = self.execute(envelope, decision, now=now)
                outcomes.append({"envelope": envelope["envelope_hash"],
                                 "job_type": envelope["job_type"],
                                 "outcome": result["status"],
                                 "result": result["result_hash"]})
            except Refused as exc:
                outcomes.append({"envelope": envelope["envelope_hash"],
                                 "job_type": envelope.get("job_type"),
                                 "outcome": "refused", "reason": str(exc)})
        return outcomes
