# Remote workbench — Desktop full / Android lite (0.9.8)

Jero's architecture, encoded exactly:

- **Desktop = full branch.** Workbench: projects, jobs, renders,
  dev, skills, queue, music, WhatsApp, GPU. The laptop is the
  remote host.
- **Android = lite branch.** TTS + local 3B heretic chat,
  node-to-node job compose/status, explicit cloud API routes
  (provider + model named, no silent switch), offline queue.
  No feature creep on Android.
- Shared: node identity, signed ledger, skills subset.

## Transport: ceti-node primary

Remote jobs are signed ceti-node envelopes. Phone/other node signs
with its identity; the laptop polls its transport — **no inbound
ports required**. Policy tiers are enforced outside the model:
auto-tier runs, mya-tier waits for approval, publish/spend/
destructive are owner-only local approval, uncertain outcomes
park in review, replay of a terminal envelope is refused,
proposer public keys are allowlisted. Results return as signed
envelopes; voice clips return with the result record.

## Cloudflare Tunnel: optional authenticated UI

For the phone UI only. Jero supplies hostname + token on the
laptop (`tunnel.ps1`, token via `CF_TUNNEL_TOKEN` environment,
never argv, never repo). The worker API still requires pairing:
6-digit code shown on the laptop (10-minute expiry, attempt cap),
session token hashed at rest with expiry, identity-signature
challenge available, audit entries in the ledger. The tunnel URL
is never public unauthenticated.

## Android build: honest state

- **PWA is the usable phone build today**: `android/` manifest +
  service worker shell + lite composer, installable from the
  tunnel/worker URL, mobile layout, offline queue in localStorage,
  Android TTS fallback. Push-like notify is WhatsApp/voice on the
  laptop — honest limits, no fake push.
- **Native APK not built/proven here** (no JDK/Android SDK proof).
  `android/native/` is a Capacitor/TWA scaffold with the local-3B
  route documented: downloadable GGUF, first-use download
  hash-pinned, llama.cpp Android, phone RAM/thermal limits real.
  PocketTTS-on-phone unproven; Android TTS is the fallback.

## Manual phone ↔ laptop test (Jero)

1. Laptop: start Background worker; open workbench, PAIR PHONE,
   note the 6-digit code.
2. Phone: open the tunnel URL `/android/`, install PWA, enter code.
3. Compose a research job (auto-tier) — expect done + signed result.
4. Compose a render — expect queued/pending per caps; approve
   locally if mya/jero tier.
5. Try a publish job — expect pending owner-only, never runs from
   the phone alone.
6. Airplane-mode compose, queue offline, reconnect, sync.
7. Kill the worker mid-job, restart — expect review parking, no
   silent duplicate run.

Automated node-to-node proof: `tests/test_098.py` (two identities,
signed proposal → tier → execution → signed result, rejection,
crash-review, replay refusal, allowlist, pairing auth, PWA shell).
