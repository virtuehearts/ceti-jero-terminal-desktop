# Changelog

## 0.4.1 (2026-12-26) — Mya's desktop system correction

Jero's correction: this is a desktop system Mya lives inside, not
the game. Jero Terminal world branding kept; nothing is a game or
simulated.

- Framing: README/AGENT.md/app system prompt/console surfaces now
  say desktop system Mya lives in, 24/7, co-sysop. MOCK HARDWARE /
  LOCAL FICTION / simulated labels removed; unwired WhatsApp/Drive
  read not paired. `World/` demoted to project workspace; Projects
  view (`node/projects.py`) lists the Jero Terminal game as a
  project she works on (plan/render/gallery). No files deleted.
- `persona.md`: Khan replaced with Mya. Khan is CETI's brain
  persona, explicitly not Mya.
- Voice always on (`node/voice.py`): PocketTTS Mya-03 resident,
  `tts_always_on` default true, spoken replies + material
  notifications, queue with interrupt/mute/volume, VOX indicator,
  text always alongside. Queue logic tested; live synthesis proves
  on the laptop.
- Node identity central: `identity_status()` honest
  present/missing/invalid surfacing, node id + fingerprint in
  console presence, backup warning, signed everything.

## 0.4 preview (2026-12-26)

Built on the 0.3 desktop preview (provenance kept: app, artwork, and
World chamber are the 0.3 build; 0.4 adds the node layer around it).

- **Node approval layer** (`node/`): secp256k1-signed job envelopes
  compatible with the `identity.dat` substrate, approval tiers
  (auto / Mya / Jero) with caps in `node/policy.json`, signed
  decisions bound to envelope hashes, expiry + nonce replay
  protection, hash-chained ledger, repo-directory transport
  (`jobs/proposals|decisions|results`), planner stub, dry-run
  executor with allowlist handlers, CLI for both sides.
- **Cloud jobs:** `cloud_inference` for the existing AMD / OpenRouter
  free / NVIDIA free routes. Provider + model explicit in the signed
  envelope, no automatic fallback, provider-switch refusal in the
  executor. Free within 20k tokens auto, to 200k Mya-approve; paid or
  over-cap escalates to Jero-only. Keys stay on the laptop.
- **Virtual terminals:** signed machine registry (`machines.json`)
  and a generated read-only terminal page per machine (SUN/DEC
  themes), showing only that machine's jobs, decisions, and results.
- **Image gallery:** JSON sidecar contract for every generated image
  (prompt, seed, model + hash, sampler, machine, envelope hash) and a
  filterable generated gallery page. Legacy images show as unknown.
- Tests for signing/tamper, tiers and caps, cloud policy, expiry,
  replay, ledger chain, registry impersonation, terminal isolation,
  gallery sidecars.

### Laptop first-run checklist (proves 0.4 on the RTX 3060)

1. Clone, extract to a short path (e.g. `C:\CETI-Jero-Terminal`),
   double-click `Start CETI - Jero-terminal.cmd`. Confirm the console
   opens and note the node id under Connections.
2. Command deck: send "Read archive.md and tell me what starts at
   03:17." First message downloads the 2.50 GB Heretic model;
   confirm a sane local reply (Heretic chat proven).
3. Images: queue one render, 512×512. First use downloads the
   ~15.5 GB MOSS bundle (25 GB free SSD). Confirm the PNG lands in
   Studio and note the time (MOSS generation proven).
4. Gallery: `python -m node.cli gallery --directory Studio`, open
   `Studio/gallery.html`, confirm the render shows; until the in-app
   sidecar hook lands it may read legacy/unknown — that is honest,
   not a failure.
5. Node layer: `python -m node.cli identity`, register the laptop,
   fill `trusted_approvers` in `node/policy.json`, propose a small
   free cloud job, approve it from Mya's side, `poll-once`, and
   confirm the signed result in `jobs/results/`.
6. Voice: play the Mya-03 sample, then generate one spoken line.

## 0.3 preview

Desktop app as shipped in `CETI-Jero-Terminal-Windows-v0.3.zip`:
pywebview DEC/SUN consoles, World chamber, local Heretic model,
PocketTTS, MOSS render queue, Kaggle launcher, background worker,
scheduled research, vector memory, QEMU test bench.

### 0.4 style rebuild + harness (2026-12-26, Jero's direction)

- JT-98 SUN console style on every new surface; Mya presence from
  real state; NODE> read-only commands; keyboard deck; POWER.
  App defaults to SUN, JT-98 header/lights/presence; gallery wired
  in-app (render() captures seed, writes JSON sidecar; Images screen
  lists gallery with JSON panels, legacy = unknown).
- Scheduler (persisted, collapse), heartbeat (30m, quiet-unless-
  material, alive/stale), harness skeleton, AGENT.md/MEMORY.md/
  HEARTBEAT.md standing files.
- WhatsApp: intent parser (chat / make image / plan / vision /
  commands), registered-sender authorization, QR pairing state
  machine + console page (fixture-labelled screenshots; live scan
  is Jero's on the laptop). Drive sync plan/interface, unpaired.
- Gemma 3 4B vision pinned from primary HF API (see README);
  model selector in app routes. Game planner template.
- QEMU workers: qemu_worker job type, tiers, watchdog, isolation
  flags, trace sidecars, workers console page. Guest image and
  live browsing remain laptop proof.
- Generation honesty: no Heretic/MOSS generation was run on the
  build box (no GPU); pins/queue/sidecar/gallery proven, laptop
  checklist below proves real generation on the RTX 3060.
