# Autonomy brain — planner, sub-agents, long-horizon goals

Credit: **Neon** (design + code, relayed by Jero 2026-12-29), integrated
and tested by Mya-here. Base `a7916f6` (v0.11.53).

Three modules sit above the PR #37 / drkkrobot primitives
(`GeneralAutonomy`, `AutonomyQueue`, `SharedStop`, `ReadOnlyMemory`,
signed dispatch) and above the initiation lane's startup/loop/handler/
home-panel wiring. They do not instantiate desktop handlers themselves.

- `node/autonomy_planner.py` — model-driven planner. Strict structured
  plans only, validated in code: known kinds, acyclic dependencies,
  frozen caps, no secret-shaped fields, no shell/publish/spend/
  destructive/merge/push, no mainnet, board SIMULATED. Invalid model
  output parks or falls back to deterministic `plan_goal`; raw prose
  never executes. Local first; cloud only explicit allowlist; provider
  failure parks, never auto-retried or silently switched.
  `ReceiptVerifier` decides complete/failed/parked from receipts, not
  model claims. `AutonomyReplanner` replans bounded times on safe
  failure only; replans cannot raise caps, switch provider, or approve
  protected work.
- `node/autonomy_subagents.py` — depth-1 sub-agents only. Scoped goal,
  frozen inherited caps (lower of parent/live), shared kill with honest
  lease-held state, signed journal, GPU/render/chat serialization.
  Output is untrusted until verified. No approve/publish/spend/merge/
  push/policy widening.
- `node/autonomy_goals.py` — persistent long-horizon goals
  (active/paused/parked/completed/failed), wake-budget heartbeat,
  routine silence / material notify, suggest-only goals and memory
  promotions, real-state `mya_suggests()` for MYA SUGGESTS.

Identity is the repo's pure-stdlib secp256k1 RFC 6979 identity
(`node/identity.py`), not Ed25519. Goal/sub-agent state is signed for
integrity with that identity; identity signs, never spends. No hot
wallet, no mainnet path, SIM sats labelled SIMULATED, signet first.

## Integration hooks for the initiation lane

1. Goal heartbeat, inside the persistent worker loop beside
   `autonomy_queue.tick`: instantiate once
   `goals = AutonomyGoalStore(root, identity, shared_stop=autonomy.shared)`;
   each tick `hb = goals.heartbeat(dispatch_fn=enqueue_goal_fn)`.
   `enqueue_goal_fn` runs `planner.plan(...)` with the goal's frozen
   caps/provider/model, parks on non-ready, else converts via
   `plan_to_queue_steps` and submits to `autonomy_queue.add` with an
   idempotency key `goal:{goal_id}:w{wakes}`. Notify only when
   `hb["silent"] is False`.
2. Post-step verification: feed receipts to
   `verifier.verify_step(step, receipt, expected_provider=...)`; on
   safe failure call `replanner.replan(...)` with used budget and
   replan count. Never auto-retry provider error, uncertain effect,
   cancelled/killed, provider mismatch, or unsafe-blocked.
3. Sub-agents: `SubAgentManager(root, identity, shared_stop=...)`,
   `run_batch(..., parent_depth=0, ...)`; verify each untrusted result
   via `verify_subagent_result` before merging into parent context.
4. Desktop-only authority: `DesktopChannel()` only from local desktop
   UI handlers — goal create/enable/pause, memory-promotion review,
   approve/recover, shared-stop release, and now also enabling writing/
   general autonomy (`configure(..., channel=DesktopChannel())`).
   WhatsApp/remote: read + suggest-only, never sign protected work.
5. MYA SUGGESTS exclusively from `goals.mya_suggests(...)` real state;
   zero synthetic fillers; taps propose/navigate, never approve.

## Safety fixes from Neon's review (verified against code)

- P0 confirmed: `SharedStop.enable_loop` lacked a desktop guard.
  Enabling a loop now requires `DesktopChannel` end to end.
- P0 confirmed in part: `files_read` was root-scoped but only refused
  `.git`/`identity.dat`/`.env`. Credential/session/`node-state` paths
  are now refused in the handler (`node/tools.py`) and pre-checked in
  `node/autonomy_dispatch.py`, so model-planned reads cannot journal
  secrets.
- P1 fixed: curated `MEMORY.md` lines rank ahead of untrusted daily
  notes in recall, so keyword-stuffed notes cannot crowd them out.
- P1 confirmed, follow-ups (queue redesign, not this branch): queue
  lease held across `run()` blocks add/cancel/resolve; caps freeze at
  tick-time task creation, not queue `add()`; head-of-line held entry
  blocks waiting entries. P2: 200-entry ceiling with no prune,
  audit-after-commit on release, retry envelope re-minting (mitigated).

## Home UI spec summary (Neon)

Command-center first, Mya always visible with real-state badge,
STOP ALL never scrolls away, parked approvals pinned above fold,
frozen-vs-live caps with "cap edits apply to newly queued work only",
checkpoint/resume desktop-only, last result stamped DATA ONLY —
UNTRUSTED, handler health from the real registry, MYA SUGGESTS 2–3
real-state cards, Board/Marketplace SIMULATED, Wallet signet/mainnet
locked/no spend. Desktop 1366x768 three-rail grid; mobile 390x844
single column by urgency, sticky kill bar, zero horizontal scroll.
Motion/voice from real state/TTS level only; reduced-motion honoured.

## Wired into Mya's home (merge-both, Jero 2026-12-29)

`node/mya_home.py` composition root now instantiates
`AutonomyGoalStore`, `AutonomyPlanner`, `ReceiptVerifier`,
`AutonomyReplanner`, and `SubAgentManager` beside `GeneralAutonomy`.
Home tick runs `goals.heartbeat(dispatch_fn=_dispatch_goal)` beside
the queue tick when enabled; dispatch plans with the goal's frozen
caps/provider/model (deterministic fallback until a live
`model_caller` is attached — no silent cloud switch), parks on
non-ready, else enqueues via `plan_to_queue_steps` with idempotency
key `goal:{goal_id}:w{wakes}`. Enabling home passes
`channel=DesktopChannel()` end to end. Status exposes long-horizon
goals and blends `goals.mya_suggests()` real-state cards into MYA
SUGGESTS (taps propose/navigate, desktop confirm for protected).
Verifier/replanner/sub-agents are instantiated and available to
handlers; post-step replan and sub-agent delegation inside handler
steps remain opt-in hooks, not forced into every step.

## Honest gaps

Dry-fixture tests only (`tests/test_autonomy_brain.py`, unsafe 0 by
design and assertion). No live LLM planner run yet (model_caller
unattached), no laptop Windows/WebView2/motion/voice/RTX proof, no
same-model head-to-head. No superiority claim over Hermes/OpenClaw
until that ledger exists.
