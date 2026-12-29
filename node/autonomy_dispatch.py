"""Opt-in read-only connection from general autonomy to SignedDispatch.

Only explicitly supplied handlers for read-only research and read-only tools
are accepted. This module does not register desktop handlers by itself.
"""
import copy
from pathlib import Path

from . import envelope as envelope_mod
from . import policy as policy_mod
from .dispatch import SignedDispatch
from .tools import FORBIDDEN, sensitive_path_refused

READ_ONLY = {
    "research": frozenset({"research"}),
    "tool": frozenset({"files_read", "gallery_list", "schedule_list"}),
}


class DispatchedHandler:
    autonomy_context = True
    claims_original = True

    def __init__(self, kind, dispatch, handlers, provider="local"):
        if kind not in READ_ONLY:
            raise ValueError("only read-only research and tools can be dispatched")
        if not isinstance(dispatch, SignedDispatch):
            raise ValueError("SignedDispatch required")
        handlers = dict(handlers)
        for name, fn in handlers.items():
            if name in FORBIDDEN or name not in READ_ONLY[kind] or not callable(fn):
                raise ValueError(f"handler {name!r} is not allowlisted")
        self.kind = kind
        self.dispatch = dispatch
        self.handlers = handlers
        self.provider = provider

    def __call__(self, payload, *, context):
        context.check_cancelled()
        env = context.envelope
        if payload != env.get("payload"):
            raise ValueError("payload does not match signed envelope")
        name = "research" if self.kind == "research" else payload.get("tool")
        fn = self.handlers.get(name)
        if fn is None:
            raise ValueError(f"tool {name!r} is not connected")
        if name == "files_read" and sensitive_path_refused(payload.get("path", "")):
            raise ValueError("protected path refused")
        if context.provider != self.provider:
            raise ValueError("dispatch provider mismatch")
        pol = context.policy
        if not isinstance(pol, dict):
            raise ValueError("dispatch policy missing")

        base = self.dispatch
        # Use the runner's freshly loaded policy, never a stale dispatcher copy.
        dispatch = SignedDispatch(base.identity, base.transport, policy=pol,
                                  ledger=base.ledger)
        if dispatch.identity.public_key != base.identity.public_key:
            raise ValueError("dispatch identity mismatch")
        if env.get("proposer_public_key") != dispatch.identity.public_key.hex():
            raise ValueError("proposal belongs to a different identity")

        execution = env
        if context.attempt > 1:
            # The owner reviewed the previous attempt. The old envelope and
            # its terminal dispatch record remain consumed.
            execution = envelope_mod.make_envelope(
                dispatch.identity, env["job_type"], copy.deepcopy(env["payload"]),
                cost=copy.deepcopy(env["cost"]),
                depends_on=env.get("depends_on"))
            if context.approval is not None:
                # Do not re-sign another party's approval with the node key.
                # A fresh envelope cannot inherit an approval for another hash.
                raise ValueError(
                    "approved dispatched step cannot be retried automatically; "
                    "discard it and queue a new task for approval")
        transport = dispatch.transport
        if not any(p.get("envelope_hash") == execution["envelope_hash"]
                   for p in transport.proposals()):
            transport.put_proposal(execution)
        if context.approval is not None:
            decision = context.approval
            ok, problems = envelope_mod.verify_decision(decision, execution)
            tier, _ = policy_mod.classify(execution, pol)
            if not ok or not policy_mod.decision_satisfies(decision, tier, pol):
                raise ValueError("dispatch approval invalid: " + "; ".join(problems))
            if decision not in transport.decisions():
                transport.put_decision(decision)

        def invoke(signed):
            context.check_cancelled()
            context.record_usage(tool_calls=1)
            detail = fn(copy.deepcopy(signed), context=context)
            if not isinstance(detail, dict) or not detail:
                raise ValueError("dispatch handler must return a nonempty object")
            return detail

        detail, _, receipt = dispatch.run(
            execution["job_type"], execution["payload"], execution["cost"],
            invoke, local_owner=False, envelope=execution)
        result = dict(detail)
        result.setdefault("provider", self.provider)
        result["dispatch_envelope"] = execution["envelope_hash"]
        result["dispatch_receipt"] = receipt["result_hash"]
        return result


def dispatched_handlers(dispatch, *, research=None, tools=None, root=None,
                        provider="local"):
    """Build a handler mapping. The caller must use the same node root."""
    if root is not None and Path(root).resolve() != Path(
            dispatch.transport.root).resolve():
        raise ValueError("dispatch and autonomy must share a node root")
    out = {}
    if research is not None:
        out["research"] = DispatchedHandler(
            "research", dispatch, {"research": research}, provider=provider)
    if tools:
        out["tool"] = DispatchedHandler(
            "tool", dispatch, tools, provider=provider)
    return out
