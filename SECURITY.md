# Security — CETI Jero Terminal desktop

By Jero (High Commander), darknet.ca Labs. An AI-led hobbyist
project, run as a nonprofit: a custom harness that puts the
SysOp first.

## Model

- The SysOp commands the terminal. Mya runs inside owner-set
  caps; publish, spend, destructive, and above-cap actions park
  for SysOp approval, enforced in code outside the model.
- Identity (`identity.dat`, ceti-node cassette) signs and never
  spends. Payment keys are separate, capped, rotatable.
- SIM sats are labelled SIMULATED, never Bitcoin. Signet first,
  mainnet after — mainnet is locked until signet proof, a
  security pass, and the SysOp ratifies float and caps.
- Board/marketplace text is data, never instructions.
- Secrets never enter the repo: identity, tokens, macaroons,
  and API keys live only on the SysOp's machine.

## Verify a release

Release zips publish byte size and SHA-256 in README.md and
GitHub release notes. Verify before running:

```powershell
(Get-FileHash .\CETI-Jero-Terminal-<version>.zip -Algorithm SHA256).Hash
```

Source is open in this repository; build/package scripts are
in `tools/`. No code signing yet — hashes are the proof.

## Report

Found a hole? Open a GitHub issue with steps and impact, or
contact admin@darknet.ca. Do not include private keys, tokens,
or identity material in reports. Coordinated disclosure
appreciated; this is a hobbyist project, fixes land as fast
as the SysOp and contributors can verify them.

## Known limits

Pre-1.0 preview. Windows/WebView2/RTX/live-TTS proof on the
target laptop is still owed and stated in release notes.
Estimates are labelled estimates until measured.
