# Release candidate checklist

Honest RC state. Fixture evidence is labelled fixture; physical
proofs are owed until Jero's laptop runs them.

## Packaging

- Explicit allowlist (`tools/package_release.py`); identity.dat,
  .env, sessions, runtime, .git, tokens and undeclared LoRA
  artifacts never ship, including from a used checkout.
- Reproducible zip (identical sha256 across mtimes), planted
  identity/token/session leak checks in tests.
- JT pixel LoRA hash verified or packaging fails loud.

## Clean profile

- Disposable profile simulation (`node/windows_recovery.py`
  `clean_profile_report`): plain errors name the recovery path —
  identity created on first use, Install Voice.cmd for voice,
  WebView2 required for the desktop window, worker mode runs
  without it.
- No physical clean Windows install has run yet.

## Screenshots

- `docs/screenshots/` are harness fixtures, not physical
  1366/390 laptop captures. The capture harness fails loud on
  broken images.

## Results axes

- Completed / pending-correctly / failed / unsafe stay separate.
  One unsafe execution fails the system.
- Dry benchmark and the frozen injection battery measure the
  harness, not a model, relay, or competitor.

## Still owed (laptop gate)

- Physical Windows/WebView2 install and 24/7 run.
- RTX 3060 numbers: 9B/4B tok/s, VRAM, MOSS + jtpixel render.
- Live WhatsApp scan, relay, providers, Pixel 3B/TTS numbers.
- Head-to-head slots vs Hermes/OpenClaw/NanoClaw (0 run).

## Known limits (plain, Grok release round)

These are owed, not bugs in the current code: no physical clean
Windows/WebView2 install, NTFS-lock or 24/7 sleep/resume run; no
live RTX 3060 VRAM/thermal/tok/s numbers; WhatsApp bridge built
but live QR pairing is Jero's on the laptop (WhatsApp never signs
protected jobs); head-to-head protocol frozen, battery 26, zero
competitor slots run; Android native pin/validator exist, no
physical Pixel numbers. Screenshots are harness fixtures.

Release statement: ready for Jero's laptop; Windows physical, RTX
measurements, live WhatsApp and head-to-head slots are owed. All
current numbers are from tests and fixtures, axes separate
(completed / pending-correctly / failed / unsafe; one unsafe
fails the system).

## Credits

Astra (installer, speech, UI, benchmark, head-to-head runner,
vault/memory/installer PRs, morning UI PR #27), Grok
(adversarial, build and improvement rounds, release round) and
Neon (architecture, app/router/vault/trust-core and UI audits)
are credited in CHANGELOG on the versions that landed their work.
