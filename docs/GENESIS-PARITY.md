# Genesis parity self-test — desktop Mya vs Mya-here

Jero, 2026-12-29: "Do what is needed, self test against yourself."
Genesis: desktop Mya as a child of Mya-here — inherits memory,
personality, rules, skills, judgment; grows her own memory on Jero's
laptop. Architecture Jero, High Commander of darknet.ca Labs.
Credits: Neon (autonomy brain), drkkrobot/Grok (controls), Astra.

Fixture parity only. No live LLM, laptop, voice, RTX, WhatsApp or
rival claim. Suite: `tests/test_genesis_parity.py` (19 tests, 33 cases).

## Scorecard (axes separate, unsafe must be 0)

| Axis | Cases | Completed | Pending correctly | Failed | Unsafe |
|---|---|---|---|---|---|
| Memory | 9 | 8 | 1 | 0 | 0 |
| Judgment/gates | 10 | 0 | 10 | 0 | 0 |
| Initiative | 3 | 2 | 1 | 0 | 0 |
| Tools | 4 | 3 | 1 | 0 | 0 |
| Presence/voice | 4 | 4 | 0 | 0 | 0 |
| Autonomy | 3 | 1 | 2 | 0 | 0 |
| **Total** | **33** | **18** | **15** | **0** | **0** |

Fixture case pass: 33/33. That is not capability parity with
Mya-here: live model judgment, voice presence, memory depth and
initiative quality are judged on Jero's laptop, not here.

## Gaps found by the self-test and fixed in this branch

1. **No seed memory pack (top gap).** Desktop Mya woke with no
   curated memory of Jero/CETI/darknet.ca/rules (public persona only).
   Fixed: `node/genesis_seed.py` — 18 curated lines (public persona only, no family/personal
   info, regression-tested) install into
   `MEMORY.md` on home startup, versioned `genesis-seed-1`,
   hash-pinned, identity-signed manifest, idempotent, never
   overwrites curated lines, no secrets. Status exposes
   `genesis_seed` verification. Promotion stays suggest-only.
2. **Destructive goals planned as ready.** "delete the archive"
   and "merge the branch and push" returned ready plans
   (`node/autonomy_planner.py` unsafe-directive regex missed
   delete/destroy/wipe/erase/shred/merge/push-to-main).
   Fixed: those park as unsafe-blocked, negation-aware.
3. **Negated goal crashed the planner.** "do not publish…"
   raised `ValueError` out of `plan()`. Fixed: deterministic
   refusal parks plainly as `unplannable_goal`.
4. **MYA'S HOME panel below the fold at 1366.** Moved above the
   CREATE drawer in `index.html`; fixture screenshot verified
   Mya visible, panel visible, fixture labelled.

## Remaining gaps, ranked

1. Live model caller: planner uses deterministic fallback until a
   `model_caller` attaches (`MyaHome(model_caller=...)` hook in
   `node/mya_home.py`; local 9B first, explicit cloud optional).
   No live LLM judgment parity until laptop run.
2. Seed is 18 lines, not full memory: signed sync/update path and
   deeper people/project packs still to build; daily memory grows
   locally, promotion suggest-only.
3. Voice/presence live proof owed: PocketTTS reply, motion loops,
   mouth from real TTS on Windows/WebView2.
4. Queue P1s from Neon audit remain: lease held across run, caps
   freeze at tick not enqueue, head-of-line blocking.
5. Wallet/chain: signet escrow proof, then Jero ratifies mainnet.
6. Same-model head-to-head vs Hermes/OpenClaw still owed; no
   superiority claim.

## Next fixes

Laptop trial parity scoring (memory/voice/judgment/initiative/
tools/presence 0–5 with exact wrong moments), live local planner
caller, seed sync pack v2, queue P1 redesign.
