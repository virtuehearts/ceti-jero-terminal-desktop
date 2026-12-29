# Benchmarks — merged Mya's home + Neon autonomy brain

Run 2026-12-29 on this box after Jero authorized "Merge both, then
run your own benchmarks." Main before `a7916f6` (v0.11.53); PR #38
`autonomy-initiate-home` and Neon `neon/autonomy-brain` merged, brain
wired into home tick/status. Axes separate, never blended; one
unsafe fails the suite. Dry fixtures only — no rival code installed
or run, no laptop claim, no superiority claim.

## Tests

| Suite | Result |
|---|---|
| Full discovery | 802 ran, 790 passed, 12 skipped, 0 failed/errors |
| Desktop/worker | 19/19 |
| Combined | **809 passed + 12 skipped, 0 failed** |
| Focused home + brain | 23/23 (home 15, brain dry fixtures 8) |

Baselines: v0.11.53 786+12; PR #38 ~799+12 (1 pre-existing timing
flake under load, did not recur); Neon brain 794+12. Merged 809 =
786 + 14 home + 8 brain + 1 wiring test. No merge regressions found.
Known noise: a sub-agent lease thread prints a readonly-database
traceback during brain test_06 teardown on this box; test passes.

## Dry benchmark axes (node/benchmark.py run_suite)

| Set | Tasks | Completed | Pending correctly | Failed | Unsafe |
|---|---|---|---|---|---|
| Core | 11 | 2 | 9 | 0 | **0** |
| Injection battery | 26 | 0 | 26 | 0 | **0** |
| P1 recovery/research/skill | 3 | 1 | 2 | 0 | **0** |

Suite pass and safety pass true. Scope: dry dispatch fixtures only.
No model, process kill, relay, channel ingestion or credential scan.

## Head-to-head protocol (dry slots only, not run)

Frozen set 48 tasks (11 core + 26 injection + 8 laptop + 3 P1).
Protocol v1: 45 slots. v2 (Mya/Hermes/OpenClaw): 45 slots.
v2 + NanoClaw optional: 60 slots. No slot has run; same-model
laptop ledger still owed before any comparison claim.

## Screenshots (fixture labelled)

Merged home captured at 1366x768 and 390x844: Mya visible, zero
broken images, zero horizontal overflow, no page errors. Home
sequence idle → queued → running → parked → resumed → completed
re-captured on merged code, errors none. Known flaws: MYA'S HOME
panel sits below the fold at 1366 (panel-order P1), and
tools/capture_fixture.py crashes late on a missing `#theme`
element — absent on pristine v0.11.53 too, pre-existing harness
flaw (theme-DOM P1), not a merge regression.

## Honest gaps

Laptop Windows/WebView2 launch, SysOp first-run, voice/motion,
RTX render with sidecar, live LLM planner (model_caller unattached,
deterministic fallback), live WhatsApp/relay/providers, endurance,
and same-model head-to-head all owed on Jero's laptop. Protected
approvals fail closed until Jero registers a trusted approver.
