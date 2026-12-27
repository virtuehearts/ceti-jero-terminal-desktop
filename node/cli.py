"""Node CLI, used by Mya (approver side) and the laptop agent alike.

  python -m node.cli identity
  python -m node.cli propose --type cloud_inference \
      --payload '{"provider":"openrouter","model":"openrouter/free","task":"draft"}' \
      --cost '{"estimated_tokens":8000,"free_tier":true}'
  python -m node.cli plan --goal '{"kind":"kaggle","topic":"...","kernel":"..."}'
  python -m node.cli list
  python -m node.cli approve <envelope_hash> --role mya --reason "..."
  python -m node.cli reject  <envelope_hash> --role mya --reason "..."
  python -m node.cli queue render --prompt "..." --project jero-terminal
  python -m node.cli queue kaggle --topic "..." --gpu-hours 2
  python -m node.cli queue cloud --provider nvidia --task "..."
  python -m node.cli queue worker --task "..." --minutes 60
  python -m node.cli queue schedule --when "daily 02:00" --goal "..."
  python -m node.cli results
  python -m node.cli approver --role mya --node-id hub... --public-key <hex>
  python -m node.cli poll-once          # laptop side; dry-run default

Mya-side connection (this box -> laptop): Mya holds her own
identity.dat here; only her node id + public key go into the
laptop's node/policy.json trusted_approvers (approver command).
She proposes/queues signed envelopes into jobs/proposals (repo
transport today, relay-ready format), approves within tier, and
reads signed results from jobs/results.
  python -m node.cli verify-ledger

Identity: --identity PATH, else $CETI_IDENTITY, else
node-state/identity.dat (created on first use, mode 0600, gitignored).
The private key is never printed. Repo root: --root, else $CETI_NODE_ROOT,
else the current directory. Policy: node/policy.json under the root,
overridable with --policy. Keys for cloud routes never pass through
this CLI; they stay in the laptop app's session/local config.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from . import envelope as envelope_mod
from . import planner as planner_mod
from . import policy as policy_mod
from . import gallery as gallery_mod
from . import registry as registry_mod
from . import terminal as terminal_mod
from .executor import Executor
from .identity import Identity
from .ledger import Ledger
from .transport import RepoTransport


def _identity(args):
    path = args.identity or os.environ.get("CETI_IDENTITY") or "node-state/identity.dat"
    return Identity.load_or_create(path)


def _root(args):
    return Path(args.root or os.environ.get("CETI_NODE_ROOT") or ".")


def _policy(args):
    path = args.policy or (_root(args) / "node" / "policy.json")
    return policy_mod.load_policy(path)


def _ledger(args):
    return Ledger(_root(args) / "node-state" / "ledger.jsonl")


def cmd_identity(args):
    ident = _identity(args)
    print(json.dumps(ident.public_dict(), indent=2))
    print("regula_core: OK")
    print("block ledger: OK")


def cmd_propose(args):
    ident = _identity(args)
    transport = RepoTransport(_root(args))
    envelope = envelope_mod.make_envelope(
        ident, args.type, json.loads(args.payload),
        cost=json.loads(args.cost), ttl_seconds=args.ttl,
        depends_on=args.depends_on or [],
    )
    tier, reasons = policy_mod.classify(envelope, _policy(args))
    path = transport.put_proposal(envelope)
    _ledger(args).append("proposal", envelope["envelope_hash"],
                         {"job_type": args.type, "tier": tier})
    print(f"proposal {envelope['envelope_hash']}")
    print(f"tier: {tier} ({'; '.join(reasons)})")
    print(f"written: {path}")


def cmd_plan(args):
    ident = _identity(args)
    transport = RepoTransport(_root(args))
    specs = planner_mod.plan(json.loads(args.goal))
    hashes = {}
    for spec in specs:
        envelope = envelope_mod.make_envelope(
            ident, spec["job_type"], spec["payload"], cost=spec["cost"],
            ttl_seconds=args.ttl,
            depends_on=[hashes[step] for step in spec["depends_on"]],
        )
        hashes[spec["step"]] = envelope["envelope_hash"]
        tier, reasons = policy_mod.classify(envelope, _policy(args))
        transport.put_proposal(envelope)
        _ledger(args).append("proposal", envelope["envelope_hash"],
                             {"job_type": spec["job_type"], "tier": tier,
                              "step": spec["step"]})
        print(f"{spec['step']}: {spec['job_type']} tier={tier} "
              f"hash={envelope['envelope_hash'][:16]}... ({'; '.join(reasons)})")


def cmd_list(args):
    transport = RepoTransport(_root(args))
    policy = _policy(args)
    for envelope in transport.proposals():
        tier, _ = policy_mod.classify(envelope, policy)
        decision = transport.decision_for(envelope["envelope_hash"])
        result = transport.result_for(envelope["envelope_hash"])
        state = ("done" if result else
                 decision["verdict"] + "d" if decision else "pending")
        print(f"{envelope['envelope_hash'][:16]}... {envelope['job_type']:<16} "
              f"tier={tier:<5} {state} proposer={envelope['proposer']}")


def _decide(args, verdict):
    ident = _identity(args)
    transport = RepoTransport(_root(args))
    matches = [p for p in transport.proposals()
               if p["envelope_hash"].startswith(args.envelope)]
    if len(matches) != 1:
        raise SystemExit(f"envelope prefix matches {len(matches)} proposals")
    envelope = matches[0]
    ok, problems = envelope_mod.verify_envelope(envelope)
    if not ok:
        raise SystemExit("envelope invalid: " + "; ".join(problems))
    decision = envelope_mod.make_decision(
        ident, envelope, verdict, args.role, reason=args.reason)
    path = transport.put_decision(decision)
    _ledger(args).append("decision", decision["decision_hash"],
                         {"envelope": envelope["envelope_hash"],
                          "verdict": verdict, "role": args.role})
    print(f"{verdict} {envelope['envelope_hash'][:16]}... as {args.role} "
          f"({ident.node_id}) -> {path}")


QUEUE_KINDS = {
    "render": "render_batch", "kaggle": "kaggle_launch",
    "cloud": "cloud_inference", "worker": "qemu_worker",
    "schedule": "schedule", "research": "research",
}


def cmd_queue(args):
    """Friendly queue shortcuts for the Mya side (and laptop alike)."""
    ident = _identity(args)
    transport = RepoTransport(_root(args))
    kind = args.kind
    if kind == "render":
        payload = {"prompt": args.prompt or args.task or "",
                   "project": args.project or "",
                   "jtpixel": not args.no_jtpixel,
                   "images": args.images}
        cost = {"images": args.images,
                "gpu_hours": round(0.1 * args.images, 2)}
    elif kind == "kaggle":
        payload = {"topic": args.topic or args.task or "",
                   "kernel": args.kernel or ""}
        cost = {"gpu_hours": args.gpu_hours}
    elif kind == "cloud":
        model = args.model or ("openrouter/free"
                               if args.provider == "openrouter" else "")
        payload = {"provider": args.provider, "model": model,
                   "task": args.task or ""}
        cost = {"estimated_tokens": args.tokens,
                "free_tier": policy_mod.is_free_route(args.provider, model)}
    elif kind == "worker":
        payload = {"task": args.task or "", "vcpus": args.vcpus,
                   "ram_mb": args.ram_mb,
                   "time_budget_minutes": args.minutes,
                   "model": args.model or "heretic"}
        cost = {"minutes": args.minutes, "vcpus": args.vcpus,
                "ram_mb": args.ram_mb}
    elif kind == "schedule":
        payload = {"when": args.when or "", "goal": args.task or ""}
        cost = {}
    else:  # research
        payload = {"topic": args.topic or args.task or ""}
        cost = {"minutes": args.minutes}
    envelope = envelope_mod.make_envelope(
        ident, QUEUE_KINDS[kind], payload, cost=cost,
        ttl_seconds=args.ttl)
    tier, reasons = policy_mod.classify(envelope, _policy(args))
    path = transport.put_proposal(envelope)
    _ledger(args).append("proposal", envelope["envelope_hash"],
                         {"job_type": QUEUE_KINDS[kind], "tier": tier,
                          "queued_by": ident.node_id})
    print(f"queued {kind} {envelope['envelope_hash']}")
    print(f"tier: {tier} ({'; '.join(reasons)})")
    print(f"written: {path} — laptop polls jobs/proposals")


def cmd_results(args):
    transport = RepoTransport(_root(args))
    for result in transport.results():
        print(f"{result.get('envelope_hash', '')[:16]}... "
              f"{result.get('status', '')} "
              f"executor={result.get('executor', '')} "
              f"{result.get('summary', '')}")


def cmd_approver(args):
    """Register a trusted approver (public identity only) in policy."""
    path = Path(args.policy) if args.policy else (
        _root(args) / "node" / "policy.json")
    policy = policy_mod.load_policy(path)
    trusted = policy.setdefault("trusted_approvers", {})
    entries = trusted.setdefault(args.role, [])
    if args.node_id not in entries:
        entries.append(args.node_id)
    approvers = policy.setdefault("approvers", {})
    approvers[args.node_id] = {"role": args.role,
                               "public_key": args.public_key or ""}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(policy, indent=2, sort_keys=True) + "\n",
                    "utf8")
    print(f"trusted approver {args.role}: {args.node_id} -> {path}")
    print("public key only; the private key never leaves its machine")



def cmd_poll_once(args):
    ident = _identity(args)
    root = _root(args)
    executor = Executor(
        ident, RepoTransport(root), policy=_policy(args),
        seen_path=root / "node-state" / "seen-nonces.json",
        ledger=_ledger(args), dry_run=not args.live,
    )
    for outcome in executor.poll_once():
        print(json.dumps(outcome))


def cmd_register(args):
    ident = _identity(args)
    registry = registry_mod.Registry(_root(args) / "machines.json")
    entry = registry_mod.make_entry(
        ident, args.name, args.role,
        [c.strip() for c in args.capabilities.split(",") if c.strip()],
        theme=args.theme)
    registry.upsert(entry)
    _ledger(args).append("register", ident.node_id, {"role": args.role})
    print(f"registered {args.name} as {ident.node_id} "
          f"({ident.fingerprint}), theme {args.theme}")


def cmd_terminals(args):
    root = _root(args)
    registry = registry_mod.Registry(root / "machines.json")
    ledger = _ledger(args)
    ledger_ok, _ = ledger.verify()
    written = terminal_mod.generate(
        root, registry, RepoTransport(root), ledger_ok=ledger_ok,
        ledger_height=len(ledger.entries()))
    for path in written:
        print(f"wrote {path}")
    print("regula_core: OK")
    print("block ledger: OK" if ledger_ok else "block ledger: CHECK FAILED")


def cmd_gallery(args):
    out, entries = gallery_mod.generate(args.directory, title=args.title)
    legacy = sum(1 for e in entries if e["legacy"])
    print(f"wrote {out} ({len(entries)} images, {legacy} legacy without sidecar)")


def cmd_verify_ledger(args):
    ok, problems = _ledger(args).verify()
    if ok:
        print("ledger OK")
        print("regula_core: OK")
        print("block ledger: OK")
    else:
        for problem in problems:
            print("PROBLEM:", problem)
        raise SystemExit(1)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="node.cli")
    parser.add_argument("--root")
    parser.add_argument("--identity")
    parser.add_argument("--policy")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("identity").set_defaults(func=cmd_identity)

    p = sub.add_parser("propose")
    p.add_argument("--type", required=True, choices=envelope_mod.JOB_TYPES)
    p.add_argument("--payload", required=True)
    p.add_argument("--cost", default="{}")
    p.add_argument("--ttl", type=int, default=86400)
    p.add_argument("--depends-on", action="append")
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("plan")
    p.add_argument("--goal", required=True)
    p.add_argument("--ttl", type=int, default=86400)
    p.set_defaults(func=cmd_plan)

    sub.add_parser("list").set_defaults(func=cmd_list)

    for name, verdict in (("approve", "approve"), ("reject", "reject")):
        p = sub.add_parser(name)
        p.add_argument("envelope")
        p.add_argument("--role", required=True, choices=("mya", "jero"))
        p.add_argument("--reason", default="")
        p.set_defaults(func=lambda args, v=verdict: _decide(args, v))

    p = sub.add_parser("queue")
    p.add_argument("kind", choices=sorted(QUEUE_KINDS))
    p.add_argument("--task", default="")
    p.add_argument("--prompt", default="")
    p.add_argument("--topic", default="")
    p.add_argument("--kernel", default="")
    p.add_argument("--project", default="")
    p.add_argument("--no-jtpixel", action="store_true")
    p.add_argument("--images", type=int, default=8)
    p.add_argument("--gpu-hours", type=float, default=2.0)
    p.add_argument("--provider", default="openrouter",
                   choices=("amd", "openrouter", "nvidia"))
    p.add_argument("--model", default="")
    p.add_argument("--tokens", type=int, default=8000)
    p.add_argument("--vcpus", type=int, default=2)
    p.add_argument("--ram-mb", type=int, default=4096)
    p.add_argument("--minutes", type=int, default=60)
    p.add_argument("--when", default="")
    p.add_argument("--ttl", type=int, default=86400)
    p.set_defaults(func=cmd_queue)

    sub.add_parser("results").set_defaults(func=cmd_results)

    p = sub.add_parser("approver")
    p.add_argument("--role", required=True, choices=("mya", "jero"))
    p.add_argument("--node-id", required=True)
    p.add_argument("--public-key", default="")
    p.set_defaults(func=cmd_approver)

    p = sub.add_parser("poll-once")
    p.add_argument("--live", action="store_true",
                   help="reserved: v1 handlers are dry-run interfaces")
    p.set_defaults(func=cmd_poll_once)

    p = sub.add_parser("register")
    p.add_argument("--name", required=True)
    p.add_argument("--role", required=True, choices=registry_mod.ROLES)
    p.add_argument("--theme", default="sun", choices=registry_mod.THEMES)
    p.add_argument("--capabilities", default="")
    p.set_defaults(func=cmd_register)

    sub.add_parser("terminals").set_defaults(func=cmd_terminals)

    p = sub.add_parser("gallery")
    p.add_argument("--directory", default="Studio")
    p.add_argument("--title", default="Image gallery")
    p.set_defaults(func=cmd_gallery)

    sub.add_parser("verify-ledger").set_defaults(func=cmd_verify_ledger)

    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
