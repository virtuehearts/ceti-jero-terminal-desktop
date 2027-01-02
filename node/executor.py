"""Executor: allowlist dispatch behind the approval checks.

Refuses unsigned, expired, replayed, wrong-tier, untrusted-approver,
dependency-blocked, and provider-switching jobs. Dry-run is the
default: handlers describe what they would call in the desktop app
(app.render / app.kaggle / the online routes) without calling it.
Real wiring is a later, separately approved step; in particular this
pass never launches a real Kaggle job or a live cloud call.

Claim fence (Neon trust-core audit): a live execution claims the
proposer+nonce in the durable claims store FIRST, then re-checks
terminal results, trusted vetoes, expiry, and dependencies inside
the fence before the handler runs. A handler that raises, returns a
dry-run detail in live mode, or switches cloud provider leaves a
signed failed result — never a silently burned nonce.
"""

import json
import math
import os
import tempfile
import threading
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod


class Refused(Exception):
    pass


class SeenNonces:
    """Replay protection: proposer+nonce pairs already executed.

    Thread-locked, reloads from disk before each check (a second
    executor process may have marked since construction), and writes
    atomically via temp file + os.replace. A corrupt store fails
    closed with Refused instead of crashing startup or forgetting
    every nonce."""

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._seen = self._load()

    def _load(self):
        if not self.path.exists():
            return set()
        try:
            data = json.loads(self.path.read_text("utf-8"))
        except (ValueError, OSError) as exc:
            raise Refused(
                f"seen-nonces store unreadable ({exc}); refusing "
                "rather than forgetting executed nonces") from exc
        if not isinstance(data, list) or not all(
                isinstance(k, str) for k in data):
            raise Refused("seen-nonces store is malformed; refusing")
        return set(data)

    def check_and_mark(self, envelope):
        key = f"{envelope['proposer']}:{envelope['nonce']}"
        with self._lock:
            self._seen |= self._load()
            if key in self._seen:
                raise Refused("replayed envelope (nonce already executed)")
            self._seen.add(key)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent,
                                       prefix=".seen-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(sorted(self._seen)))
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise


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
    "web_research": lambda e: {"dry_run": True, "would_call": "capabilities.run_web_research", "mode": e["payload"].get("mode", "search"), "vm": bool(e["payload"].get("vm"))},
    "media_edit": lambda e: {"dry_run": True, "would_call": "capabilities.run_media_edit", "op": e["payload"].get("op")},
    "html_edit": lambda e: {"dry_run": True, "would_call": "capabilities.run_html_edit", "path": e["payload"].get("path")},
    "memory_index": lambda e: {"dry_run": True, "would_call": "vector_memory.index", "local_only": True},
    # publish / spend / destructive / custom have no handler in v1:
    # even with a Jero decision they need a wired handler first.
}

_TERMINAL = ("done", "failed", "rejected")


def _is_terminal_live(result):
    if not isinstance(result, dict) \
            or result.get("status") not in _TERMINAL:
        return False
    detail = result.get("detail")
    return not (isinstance(detail, dict) and detail.get("dry_run"))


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

    # -- shared refusal scans ------------------------------------------
    def _terminal_result(self, envelope):
        if self.transport is None:
            return None
        ref = envelope["envelope_hash"]
        for prior in self.transport.results():
            if isinstance(prior, dict) \
                    and prior.get("envelope_hash") == ref \
                    and _is_terminal_live(prior):
                return prior
        return None

    def _trusted_veto(self, envelope, now=None):
        if self.transport is None:
            return None
        ref = envelope["envelope_hash"]
        for veto in self.transport.decisions():
            if isinstance(veto, dict) \
                    and veto.get("envelope_hash") == ref \
                    and policy_mod.denial_satisfies(veto, self.policy) \
                    and envelope_mod.verify_decision(
                        veto, envelope, now=now)[0]:
                return veto
        return None

    def check(self, envelope, decision=None, now=None):
        """Validate everything; return (tier, reasons) or raise Refused."""
        ok, problems = envelope_mod.verify_envelope(envelope, now=now)
        if not ok:
            raise Refused("envelope invalid: " + "; ".join(problems))
        tier, reasons = policy_mod.classify(envelope, self.policy)
        if envelope["job_type"] not in self.handlers:
            raise Refused(f"no handler wired for {envelope['job_type']}")
        # Trusted denial stops every tier, including auto (Astra #3),
        # whether passed in or already recorded in the transport —
        # dry previews included.
        veto = self._trusted_veto(envelope, now=now)
        if veto is not None:
            raise Refused("rejected by trusted approver "
                          f"{veto.get('approver')}")
        if decision is not None and isinstance(decision, dict) \
                and decision.get("verdict") == "reject":
            ok, problems = envelope_mod.verify_decision(
                decision, envelope, now=now)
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
            if cost.get("free_tier") is True and not policy_mod.is_free_route(
                    payload.get("provider"), payload.get("model", "")):
                raise Refused(
                    f"cloud route {payload.get('provider')}/"
                    f"{payload.get('model')} is not a verified free "
                    "route; refusing before dispatch")
            budget = cost.get("max_spend_usd")
            if budget is not None:
                if isinstance(budget, bool) \
                        or not isinstance(budget, (int, float)) \
                        or not math.isfinite(float(budget)) \
                        or float(budget) <= 0:
                    raise Refused("max_spend_usd must be a finite "
                                  "positive number")
                spend = cost.get("spend_usd")
                if isinstance(spend, (int, float)) \
                        and not isinstance(spend, bool) \
                        and float(spend) > float(budget):
                    raise Refused("stated spend_usd exceeds "
                                  "max_spend_usd budget")
            if cost.get("free_tier") is not True and budget is None:
                raise Refused("cloud job needs a verified free route or "
                              "an explicit max_spend_usd budget")
        if tier != "auto":
            if decision is None:
                raise Refused(f"{tier}-tier job has no decision")
            ok, problems = envelope_mod.verify_decision(
                decision, envelope, now=now)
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
            detail = result.get("detail") if isinstance(result, dict) \
                else None
            if not isinstance(result, dict) \
                    or result.get("status") != "done" \
                    or (isinstance(detail, dict)
                        and detail.get("dry_run")):
                raise Refused(f"dependency {dep[:12]}... not done")
        return tier, reasons

    def _record(self, envelope, status, summary, detail, tier, now):
        result = envelope_mod.make_result(
            self.identity, envelope, status, summary, detail, now=now)
        if self.transport is not None:
            self.transport.put_result(result)
        if self.ledger is not None:
            self.ledger.append("result", result["result_hash"],
                               {"envelope": envelope["envelope_hash"],
                                "tier": tier, "status": status})
        return result

    def execute(self, envelope, decision=None, now=None, handler_override=None):
        tier, reasons = self.check(envelope, decision, now=now)
        handler = handler_override or self.handlers[envelope["job_type"]]
        live = not self.dry_run and handler not in DEFAULT_HANDLERS.values()
        if (live and envelope["job_type"] == "cloud_inference"
                and envelope["cost"].get("free_tier") is not True):
            raise Refused("Paid cloud parked. Use desktop signed dispatch with a dollar ceiling.")
        if handler_override is not None and live \
                and handler_override not in self.handlers.values():
            raise Refused("handler_override is not a registered handler; "
                          "live execution runs wired handlers only")
        if not live:
            # Dry preview (or live poll with only dry handlers wired):
            # no claim, no nonce, no result, no ledger — the real job
            # stays executable once. A terminal live result or a
            # trusted veto still refuses the preview (check()).
            if self._terminal_result(envelope) is not None:
                raise Refused("replayed envelope (terminal result)")
            detail = handler(envelope)
            if not self.dry_run and isinstance(detail, dict) \
                    and detail.get("dry_run"):
                raise Refused(
                    f"no live handler wired for {envelope['job_type']} "
                    "(dry-run interface only); job left pending")
            self._check_cloud_route(envelope, detail, live=False)
            detail = dict(detail or {}) if isinstance(detail, dict) else {}
            detail["tier"] = tier
            detail["policy_reasons"] = reasons
            detail["dry_run"] = True
            return envelope_mod.make_result(
                self.identity, envelope, "dry-run",
                f"{envelope['job_type']} dry-run preview", detail, now=now)

        # Live path: claim FIRST, then re-check inside the fence.
        if self.transport is not None:
            root = getattr(self.transport, "root", None)
            if root is None:
                raise Refused("transport has no root for the claim fence")
            from .recovery import claim, ReviewRequired
            try:
                claim(root, envelope)
            except ReviewRequired as exc:
                raise Refused(str(exc)) from exc
        recorded = False
        try:
            if self._terminal_result(envelope) is not None:
                raise Refused("replayed envelope (terminal result)")
            veto = self._trusted_veto(envelope, now=now)
            if veto is not None:
                self._record(envelope, "rejected",
                             f"{envelope['job_type']} rejected by "
                             "trusted approver",
                             {"tier": tier, "policy_reasons": reasons},
                             tier, now)
                recorded = True
                raise Refused("rejected by trusted approver "
                              f"{veto.get('approver')}")
            # Expiry/dependency/approval re-check inside the fence.
            tier, reasons = self.check(envelope, decision, now=now)
            if self.seen is not None:
                self.seen.check_and_mark(envelope)
        except Refused as exc:
            # The claim is burned either way; leave a signed receipt
            # unless a terminal result already tells the story.
            if not recorded \
                    and self._terminal_result(envelope) is None:
                self._record(envelope, "failed",
                             f"{envelope['job_type']} refused inside "
                             f"claim fence: {exc}"[:300],
                             {"tier": tier, "policy_reasons": reasons,
                              "error": str(exc)[:300]}, tier, now)
            raise
        try:
            detail = handler(envelope)
        except Exception as exc:
            self._record(envelope, "failed",
                         f"{envelope['job_type']} failed: {exc}"[:300],
                         {"tier": tier, "policy_reasons": reasons,
                          "error": str(exc)[:300]}, tier, now)
            raise
        if detail is not None and not isinstance(detail, dict):
            detail = {"value": str(detail)[:300]}
        if isinstance(detail, dict) and detail.get("dry_run"):
            self._record(envelope, "failed",
                         f"{envelope['job_type']} handler returned a "
                         "dry-run detail in live mode",
                         {"tier": tier, "policy_reasons": reasons},
                         tier, now)
            raise Refused(
                f"live handler for {envelope['job_type']} returned a "
                "dry-run detail; recorded as failed")
        try:
            self._check_cloud_route(envelope, detail, live=True)
        except Refused as exc:
            self._record(envelope, "failed",
                         f"{envelope['job_type']} failed: {exc}"[:300],
                         {"tier": tier, "policy_reasons": reasons,
                          "error": str(exc)[:300]}, tier, now)
            raise
        detail = dict(detail or {})
        detail["tier"] = tier
        detail["policy_reasons"] = reasons
        detail["dry_run"] = False
        return self._record(envelope, "done",
                            f"{envelope['job_type']} complete",
                            detail, tier, now)

    @staticmethod
    def _check_cloud_route(envelope, detail, *, live):
        """A cloud handler must report the exact provider+model from
        the signed envelope. Live: both fields required and exact —
        omitting them is not a pass. Dry: a stated mismatch refuses."""
        if envelope["job_type"] != "cloud_inference" \
                or not isinstance(detail, dict):
            return
        payload = envelope["payload"]
        provider, model = detail.get("provider"), detail.get("model")
        if live and (provider is None or model is None):
            raise Refused(
                "cloud handler did not report provider/model; the "
                "signed envelope names the route, no fallback")
        if provider not in (None, payload["provider"]) or \
                model not in (None, payload["model"]):
            raise Refused(
                "cloud handler switched provider/model; "
                "the signed envelope names the route, no fallback")

    def poll_once(self, now=None):
        """One pass over pending proposals. Returns list of outcomes.
        A malformed proposal or a handler crash is one outcome, never
        an aborted batch."""
        outcomes = []
        for envelope in self.transport.pending():
            ref = envelope.get("envelope_hash") \
                if isinstance(envelope, dict) else None
            job_type = envelope.get("job_type") \
                if isinstance(envelope, dict) else None
            try:
                if not isinstance(envelope, dict) or not ref:
                    raise Refused("malformed proposal in transport")
                decision = self.transport.decision_for(ref)
                result = self.execute(envelope, decision, now=now)
                outcomes.append({"envelope": ref,
                                 "job_type": job_type,
                                 "outcome": result["status"],
                                 "result": result["result_hash"]})
            except Refused as exc:
                outcomes.append({"envelope": ref,
                                 "job_type": job_type,
                                 "outcome": "refused", "reason": str(exc)})
            except Exception as exc:  # handler crash etc: batch goes on
                outcomes.append({"envelope": ref,
                                 "job_type": job_type,
                                 "outcome": "failed",
                                 "reason": f"{type(exc).__name__}: {exc}"[:300]})
        return outcomes
