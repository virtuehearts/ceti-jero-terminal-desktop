# Codespace clean-room test — Genesis desktop Mya v0.11.56

Repo: `virtuehearts/ceti-jero-terminal-desktop`
Branch: `genesis/parity-self-test`
Purpose: prove a fresh checkout passes with no local state, no secrets,
and no pre-installed environment. Fixture parity only — this does not
prove a live model, voice, presence, or laptop behaviour.

## Blocker on the prep box (honest status)

`gh` is **unauthenticated** on the box where this pack was prepared
(`gh auth status` → "You are not logged into any GitHub hosts").
No Codespace was created from here, and no token was pasted or stored.
Jero (or an authenticated session) opens the Codespace; the script
below is the whole run.

## Open the Codespace

GitHub → `virtuehearts/ceti-jero-terminal-desktop` → branch
`genesis/parity-self-test` → Code → Codespaces → Create codespace on
`genesis/parity-self-test`. Any default Linux image with Python 3.11+
works; no devcontainer, GPU, or secrets are required.

## One command

Paste this single block into the Codespace terminal at the repo root:

```bash
bash -euo pipefail -c '
python3 --version
rm -rf .venv-cleanroom
python3 -m venv .venv-cleanroom
.venv-cleanroom/bin/python -m pip install --upgrade pip
.venv-cleanroom/bin/python -m pip install -r requirements.txt
echo "== genesis parity =="
.venv-cleanroom/bin/python -m unittest tests.test_genesis_parity -v 2>&1 | tee /tmp/parity.log
echo "== full discovery =="
.venv-cleanroom/bin/python -m unittest discover -s tests -v 2>&1 | tee /tmp/discovery.log
echo "== desktop + worker =="
.venv-cleanroom/bin/python -m unittest test_desktop test_worker -v 2>&1 | tee /tmp/desktop-worker.log
echo "CLEANROOM DONE"
tail -n 3 /tmp/parity.log /tmp/discovery.log /tmp/desktop-worker.log
'
```

Notes:

- Dependencies come only from the repo's own `requirements.txt`
  (pinned `cryptography`, `segno`; `pywebview` is Windows-only and is
  skipped on Linux by its environment marker). Optional addons
  (voice, Kaggle) are deliberately **not** installed — headless tests
  must not need them.
- `rm -rf .venv-cleanroom` makes reruns truly clean; nothing is reused
  from a previous venv or from `runtime/`.
- No environment variables, API keys, or network calls beyond `pip`
  are needed. If a test asks for a secret, that is a failure to report,
  not something to supply.
- `set -o pipefail` (via `-euo pipefail`) means a failing suite fails
  the whole command even though output is piped through `tee`.

## Expected counts (baseline, 2026-12-29 prep box)

| Suite | Expected |
|---|---|
| Genesis parity (`tests.test_genesis_parity`) | **18 tests, OK** (32 cases inside: 17 completed, 15 pending-correctly, 0 failed, 0 unsafe) |
| Full discovery (`tests/`) | **826 cases, exit 0** — 814 passed + 12 skipped |
| Desktop + worker (`test_desktop`, `test_worker`) | **19 tests, OK** |
| Combined headline | **833 passed + 12 skipped** |

Caveat on the discovery split: on the prep box the loader count (826)
and exit 0 were verified directly; the 814+12 split was inferred from
the prior 796+12 baseline plus the 18 new parity tests because the
summary tail was lost to stdout noise. The Codespace run is where the
exact `Ran 826 tests … OK (skipped=12)` line gets captured cleanly —
paste that line back verbatim. If the counts differ, report the actual
numbers; do not adjust the baseline to match.

## Pass / fail reading

- Pass: `CLEANROOM DONE` prints, all three tails end in `OK`
  (discovery with `skipped=12`), counts match the table.
- Fail: command exits non-zero, any `FAIL`/`ERROR`, a count mismatch,
  or a secret/network demand. Keep `/tmp/*.log` and report the first
  failing test name plus the tail lines — that is the bug report.
- A green Codespace run proves clean-room reproducibility only.
  Laptop Windows/WebView2, voice, presence, and live-model proofs
  remain separate gates (see `ALIVE-GAPS.md`).
