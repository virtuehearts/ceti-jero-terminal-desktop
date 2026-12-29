# Mya's home — general autonomy initiated

Jero, 2026-12-29: "We want the laptop app to be Mya's home."

`node/mya_home.py` is the composition root. It grafts, and does not
rewrite, the existing stack: `GeneralAutonomy` (Grok/drkkrobot
spec), drkkrobot's autonomy controls (shared stop/caps, signed
journal, reviewed recovery, queue, read-only signed-dispatch
adapter, bounded trust-tagged memory), and Astra's writing
checkpoints (their own loop, untouched).

## What lives here

- Startup (`app.start_mya_home`, called from the persistent-loop
  start in desktop and worker mode) instantiates the home with node
  identity, `node/policy.json`, shared stop/caps, signed
  checkpoints/journal, audit log and bounded trust-tagged memory.
  Starting never enables: the kill-switch state persists and the
  SysOp enables from the home panel.
- The persistent loop ticks the home every wake with the shared
  wake budget. Single-instance guards (in-process + queue/autonomy
  leases), queue-key dedupe, interrupted/uncertain work holds —
  never replayed. Kill/restart resumes the remainder only.
- Real handlers through signed envelopes and policy tiers:
  research (public https only, cited, untrusted-tagged;
  login/purchase/download parks), schedule (create/list; changes
  park), skill (enabled approved only; tampered/disabled refuse;
  creation/enable parks), tool/file/gallery (scoped read-only via
  signed dispatch), code/dev (`mya/*` branches, allowlisted
  runners; merge/push parks), render/image-edit (RTX/MOSS station
  queue + gallery sidecars + governor; over-cap parks),
  board/node.b (SIMULATED proposals only), writing/memory
  (suggest-only promotion, never silent curated writes).
- No shell/publish/spend/destructive handler exists.
  Publish/spend/destructive/merge/push/over-cap park for the SysOp
  on the desktop. WhatsApp never signs protected work
  (`DesktopChannel` is constructed only in the desktop composition
  root; `Bridge.home` is absent from remote/WhatsApp dispatch).
  No silent provider switching; provider failure parks. Mainnet
  locked; SIM labelled.
- Approvals fail closed: the desktop tap signs the exact parked
  step, and the decision must still satisfy `trusted_approvers` in
  policy. Register the approver (`python -m node.cli approver`);
  an empty list means protected steps stay parked, by design.
- Command center: MYA'S HOME panel (goal/task/step, queue, caps
  used/remaining, kill switch, parked approvals, checkpoint/
  resume, last receipt, handler health, plain reasons) and
  MYA SUGGESTS 2–3 real-state actions whose taps propose/navigate
  only. Presence follows real task state; the mouth still follows
  real TTS level only. Voice announces material starts, parks,
  completions and failures through the existing queue; mute is
  respected except urgent parked approvals.

## Proof and gaps

Fixture screenshot sequence (real runtime states, fixture
fetch/render, labelled): `tools/capture_home_sequence.py`.
Laptop proof still owed on Jero's machine: Windows/WebView2
launch, SysOp first-run, voice, motion, local model reply, one
research task, one render with sidecar, kill/resume, parked
approval. No superiority claim until the same-model head-to-head
ledger exists.
