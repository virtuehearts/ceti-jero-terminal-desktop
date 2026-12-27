# Mya — CETI Jero Terminal Release

**0.11 preview** · darknet.ca Labs · public repository

Mya runs inside the CETI Jero Terminal release — a desktop
system she lives inside on Jero's laptop (RTX 3060, 6 GB
VRAM, 16 GB RAM), awake 24/7 — a version of Mya on his own iron.
She renders images, plans and runs Kaggle and cloud jobs, keeps the
schedule, and works on projects from the laptop; the Jero Terminal
game is a project she works on, not what this system is. Jero
Terminal world branding and artwork throughout. Nothing is a game
or simulated: node identity, jobs, and voice are real, or stated
plainly as not paired / not connected. Every consequential job is
approved through the signed node layer. PocketTTS voice (Mya-03) is
always on by default.

Artwork produced with a custom model via MGPU.

## 0.11 — make ours better + head-to-head surface

Jero: "Make ours better" / "make sure we can show head to head
results." Gaps vs NanoClaw/Hermes closed where code can close them:

- Benchmark axes (`node/benchmark.py`): completed /
  pending-correctly / failed / unsafe, safety pass/fail — one unsafe
  execution fails the suite. Crash, remote-tamper and
  prompt-injection-publish tasks added. Dry run: 2 completed +
  6 pending-correctly, 0 failed, 0 unsafe. CSV/JSON export.
- Head-to-head panel (`node/comparison.py`): Mya vs NanoClaw vs
  Hermes across approvals, crash honesty, isolation, vault, remote
  trust, memory/skills, autonomy, hardware, presence, evidence.
  Rival numbers cited and labelled measured vs marketing. No rival
  code installed or run here; laptop head-to-head pending.
- Credential vault (`node/vault.py`, VAULT.md): separate vault
  process injects cloud keys at the provider gateway boundary; the
  agent process never holds raw keys. Provider host/path/method
  allowlist, audit without secrets, Windows DPAPI storage. Jero sets
  secrets in his own terminal: `python -m node.vault set openrouter`.
- Dev isolation (`node/isolation.py`): container/QEMU-first,
  egress denied by default, mount allowlist, credential paths
  refused; host fallback labelled and owner-approved, never silent.
- Memory search (`node/memory_search.py`): SQLite FTS5 over
  curated/daily/session memory, bounded 2,200-char wake snapshot,
  Jero-reviewed promotion workflow.
- Tool registry (`node/tools.py`): scoped files, git branch,
  isolated test runner, gallery, music, schedule, router send,
  memory search, vault request — tiered in code; publish/spend/
  destructive/shell tools do not exist. Planner maps steps to tools.
- Skills hub: local index, import review queue, search. No remote
  fetch; imports still land disabled/inert for Jero approval.
- Tests: 289 node/harness + 19 desktop/worker = 308/308.


## Install / fresh checkout

Windows release: double-click `Start CETI - Jero-terminal.cmd`
(or `Background worker.cmd`); `setup.ps1` creates the private
`runtime/env` venv and installs the pinned `requirements.txt`
into it — no global installs. Launchers validate installed
packages on every startup and repair stale installations
automatically; a verified core install carries the `ready092`
marker. Core install needs no Node/WhatsApp, so local chat
installs clean without them. See [Windows setup](WINDOWS-SETUP.md)
for the separate Voice, Kaggle and WhatsApp installers — run
`Install Voice.cmd`, `Install Kaggle.cmd`, or
`Install WhatsApp.cmd` before first use of those features.

Linux/macOS/headless (e.g. a Codespace), exact steps:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py --worker
```

`requirements.txt` pins `cryptography` + `segno` (and `pywebview`
on Windows only, for the desktop window). Optional Voice and Kaggle components
are installed separately into their own
private envs under `runtime/` — they are not base requirements.

Serving: desktop mode renders in a pywebview window and serves
no HTTP. Worker mode serves localhost only — verify a fresh
install with:

```sh
curl -s http://127.0.0.1:8765/health   # {"ok": true, "mode": "worker", ...}
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8765/   # 200
```

`/` in worker mode is a read-only preview of the command-center
HTML; interactive actions need the desktop window (Bridge js_api).
Port override: `MYA_WORKER_PORT=<port>`; `MYA_WORKER_PORT=0`
disables worker HTTP.

## Next features (0.10)

Review rows resolve in-app, local-owner only (mark done/failed,
fresh resubmit, cancel; ledger-audited). Stricter-policy recovered
jobs park pending owner approval instead of review-forever.
Thermal/power governor pauses render batches on GPU heat, power
or battery (unknown probes stay unknown) and auto-switches
presets day/night/battery. Planner v2 accepts a validated local
model draft with template fallback and bounded re-plan; it never
approves its own work. Benchmark suite scores fixed tasks in dry
mode through signed dispatch — explicitly not a Hermes claim
without a baseline run. Endurance soak harness simulates 7 days
accelerated; a real laptop soak is still owed.

## CETI router + creation-ready (0.9.9)

Node-to-node runs over the same CETI router for every peer,
**authenticated before any IP disclosure**: signed announce
(node id + public key + capabilities, no IP) → mutual nonce
challenge against the allowlist → relay-only envelopes (peers
never learn each other's IP; payload sealed to the recipient
key, ECDH + AES-256-GCM). Direct mode is optional, only after
mutual auth plus per-node approval, IP inside the sealed signed
handshake. Allow/deny/mute per node with per-node service
permissions (tts/image/chat/jobs); failed auth drops silently,
rate-limited and audited. Endpoint `CETI_ROUTER_URL`
(default `https://relay.darknet.ca`), token env-only. See
[ROUTER.md](ROUTER.md). Live-relay proof still owed.

Creation-ready: workbench CREATE panel and Android lite subset
compose signed jobs in one tap — render batch (jtpixel +
MOSS-uncensored stack), story chapter, music track, dev task,
research — results return signed.

## Workbench + remote + Android lite (0.9.8)

Branch split: **Desktop = full branch** (workbench, renders, dev,
skills, queue, music, WhatsApp, GPU — the laptop is the remote
host). **Android = lite branch** (TTS + local 3B heretic chat,
node-to-node job compose/status, explicit cloud routes, offline
queue; no feature creep). Shared identity/ledger/skills subset.

Remote jobs travel as signed ceti-node envelopes — laptop polls,
no inbound ports required, tiers enforced, protected work
owner-only local approval, replay refused, allowlisted proposers.
Cloudflare Tunnel is an optional authenticated UI path
(`tunnel.ps1`; hostname/token Jero-supplied on laptop, never in
repo; pairing-code auth always). Android PWA (`android/`) is the
usable phone build today; native APK + on-phone 3B are scaffold,
not built/proven here. See [REMOTE.md](REMOTE.md).

## Screenshots

Fixture-labelled captures (real UI, fixture profile data).
Artwork produced with a custom model via MGPU.

| Workbench (Desktop full) | Workbench narrow | Android lite |
|---|---|---|
| ![Workbench desktop](docs/screenshots/workbench-desktop.png) | ![Workbench narrow](docs/screenshots/workbench-narrow.png) | ![Android lite](docs/screenshots/android-lite.png) |

| Chat | Music synth | Voice |
|---|---|---|
| ![Chat](docs/screenshots/chat-desktop.png) | ![Music synth](docs/screenshots/music-synth.png) | ![Voice](docs/screenshots/voice-desktop.png) |

| Skills | Dev context | Skills context |
|---|---|---|
| ![Skills](docs/screenshots/skills-desktop.png) | ![Dev context](docs/screenshots/dev-context.png) | ![Skills context](docs/screenshots/skills-context.png) |

## Persistent loop wired (0.9.7)

Mya wakes herself now: a loop timer (60s tick, single-instance
guarded) writes the heartbeat every 30 minutes (quiet unless
material), ticks the persisted scheduler — due schedules become
signed proposals through policy tiers, protected tiers left
pending for approval, never self-approved, missed runs collapsed
to one catch-up — runs the harness wake (AGENT.md / MEMORY.md /
HEARTBEAT.md loaded, template plans propose signed jobs), and
notifies proactively on material changes only (approval needed,
job done/failed/review, schedule fired, heartbeat material):
voice queue (mute respected) plus WhatsApp when paired, honestly
"not paired" otherwise, deduped and rate-limited. Daily memory
notes append to `memory/YYYY-MM-DD.md`; curated MEMORY.md is
never auto-rewritten (promotion suggestions only); embedding
runs when the embed server is up, else queues to
`node-state/embed-queue.jsonl`. Station queue packing batches
renders under one MOSS load with CPU/research backfill; chat
preempts between images. Autostart is off by default:
`.\autostart.ps1 -Enable` registers a logon Task Scheduler job
for the background worker with bounded restart-on-crash.
Dry-run ticks mutate nothing. Laptop proof (Windows autostart,
live WhatsApp notify, long-session endurance) still owed.

## UI audit + voice presence (0.9.4)

PR #17 (Astra) merged: her UI/aliveness audit found Mya nearly
vanished off Home (20 px of presence rail at 1366x768), narrow
windows hid controls, and idle decoration could imply activity
during silence. The presence rail (transparent expression head,
state, playback trace) now stays visible across all sections
with navigation scrolling independently; the full portrait stays
on Home. Narrow layouts put the rail above a horizontal nav
strip with the NODE> prompt in the first screen; keyboard focus
survives dashboard refresh; the 29 synth sliders and audio
controls have explicit names; contrast improved. Fake-activity
cues (idle sine, timed gaze swaps, permanent lamps) are gone —
presence follows approval, playback, running, idle, in that
order, from real state only.

Voice fix on merge: the startup briefing / notification audio
now drives the speaking waveform like reply clips do. Each audio
element owns its analyser; the active element is tracked so
replaying clip A after B points the waveform back at A, and a
stale pause from a non-active clip cannot clear the speaking
state. Covered by `tests/test_094.py` (A -> B -> A sequence).

## Destination context, playback sessions, queue recovery (0.9.5)

Astra PRs #19, #18, #20 merged (in that order), credited:

- #19 Dev/Skills destination context: opening Dev or Skills now
  lands on the shared destination with the selected project /
  installed skill summary and a return link, instead of losing
  context (the last open item from the #17 audit).
- #18 Playback presence sessions: every playback (briefing,
  notification, reply clip, replay) is a clip-ID session;
  playing/pause/ended/interrupt acknowledgements bind to that
  session, so a stale event from a superseded clip cannot clear
  speaking state or ack the wrong clip. Briefing audio hooks
  once, with its filename, through `watchPlayback`. Interrupt
  reports honestly. A -> B -> A replay mints a new clip ID and
  reclaims its own analyser.
- #20 Signed queue crash recovery: durable claim before a
  handler starts, signed results reconcile interrupted rows and
  repair missing ledger entries, and a crash between claim and
  signed result parks the job in **review — never auto-retry**,
  because the effect may or may not have happened. See
  [QUEUE-RECOVERY.md](QUEUE-RECOVERY.md) for the review
  procedure and limits: no in-app review resolution yet,
  stricter-policy jobs park, no fence without a transport root,
  Windows SQLite unverified, stop the old worker before
  upgrading.

Windows WebView2, DPI scaling, Narrator, live PocketTTS, and
RTX render/swap remain laptop proofs.

## Outputted-audio waveform (0.8.1)

Per-message voice clips render the Hub-style cyan bar waveform,
computed from the actual generated samples (`node/voice_output.py`
decodes WAV PCM peaks; the frontend decodes via WebAudio when peaks
are not supplied) — no audio, no waveform, never decorative bars.
PLAY/PAUSE with playhead progress, click-to-seek, Save voice
(download), SHARE (Web Share file where supported, clipboard
fallback), filename `voice-local-<epoch-ms>.wav`, duration. Chat
actions COPY / DELETE / REGENERATE / GENERATE VOICE; trace line
shows real memories-used count and model. TTS-always-on replies
attach their clip to the message and play; clip data URIs are never
persisted in desktop.json (filename + peaks only, reloaded from
Studio via `voiceClip`). The phosphor-green Mya04 presence waveform
remains the live-speaking view; cyan bars are the outputted clip.

## Synthesis system + unified command center (0.8)

Expanded music view (EXPAND SYNTHESIS SYSTEM, or NODE> `synth`):
the full engine exposed — 29 live knobs (pad detune/brightness/
drift/wow/grains, motif density/tension, piano decay+harmonics,
bell partials 2.76x/5.4x + decay, shimmer ghost, arp, hall
mix/decay, ping-pong echo time/feedback/mix, chorus
rate/depth/mix, shimmer mix/feedback, sidechain breath, pulse,
tempo, master), 8 layer toggles (pads/drone/motif/arp/pulse/
texture/grains/ghosts), spectrum + waveform scopes (cyan, music
bus), voice count. Track presets load from each track; user
presets save signed by node identity (`runtime/music-presets.json`,
unsigned stated plainly without identity), load, export JSON;
mutate/randomize stay within musical bounds. Knobs are real:
bus params apply live, note params apply to new voices.

Unified command center: Mya's full game-file portrait
(`assets/portrait/`, from The Source) is the central presence,
swapping with real state (standing/explaining/listening/
concerned); a persistent presence rail (terminal avatar, state,
voice waveform) stays with her across every panel.

Voice waveform, Mya04 style: phosphor-green CRT canvas in the
command center, presence rail, and Voice panel. Levels come
only from a real WebAudio analyser on PocketTTS playback;
silence is a flat labelled reference line, never faked
speech. Music scopes stay cyan so voice and music read apart.

## Music + Mya alive (0.7)

CETI sound engine vendored (`music/engine.js`): PlantLab
detuned-synth lineage (analog synth v3, engine v2 granular
cloud), EMU8000-style sends in WebAudio. 16 deep-space ambient
tracks — slow synth pads, detuned EMU8000 character — 10 curated
from Bank B plus 6 new compositions, deterministic seeds,
manifest `music/tracks.json` (hash signed by identity.dat when
present). Player in the command center: play/pause/next, track
list, volume, ambience on by default, ducks under Mya's voice.
NODE> `music play/pause/next`, `tracks`; WhatsApp same commands.
Credits: GeneralUser GS soundfont by S. Christian Collins
(License v2.0, game FluidSynth path); GMGSx by Kenneth Rundt.

Mya alive: transparent expression heads from The Source
(`assets/heads/`, inventory in `assets/INVENTORY.md`) layered
over world scenes; presence state from real state only
(idle/speaking/thinking/alert), breathing + speaking glow,
reduced-motion respected. No fake lip-sync — speaking is a
VOX/glow indicator synced to the voice queue.

```
regula_core: OK
block ledger: OK
```

## What is here

- **Skills expansion (0.9.6):** Claude-style and OpenClaw
  workspace skills import from folder/zip — inert, disabled,
  provenance-recorded, unsigned-labelled until Jero approves;
  scripts run only as signed jobs. Declared permissions
  (read/write/network/queue/publish/spend/destructive) gate
  actions in code; publish/spend/destructive always Jero-tier.
  Custom skills created in the Skills panel (Mya drafts from a
  description), dry trial run, versioned + node-signed, rollback,
  Claude-compatible zip export. Bundled pack now 12 own-written
  skills. See `SKILLS.md`.
- **Dev mode + skills + image editing + GitHub + story (0.6):**
  Mya takes over Jero Terminal game development — read/plan/edit/
  test/screenshot/commit on `mya/*` branches with diff + receipts;
  merge and push are Jero-tier, enforced in code. Skills registry
  (`skills/*/SKILL.md`, versioned + signed; new skill needs Jero's
  first approval, refinements are Mya-tier; starters: render-batch,
  renpy-scene, kaggle-launch, x-post-draft). Image editing: MOSS
  img2img/inpaint/upscale/bg-swap with jtpixel + uncensored LoRA
  stacking, 6 GB presets, sidecars recording source hash + ops.
  GitHub pairing like Mya-here: per-repo deploy key generated on the
  laptop (private key in `runtime/github/`, gitignored, never leaves
  the laptop; public key shown for Jero to add), device-flow OAuth
  option (token local only), bundled-Chromium browser route for
  repo-create/deploy-key with Jero present for 2FA; pushes/uploads/
  releases are Jero-tier jobs. Story rating toggle: canon branch
  clean, R-rated branch edited with local uncensored models only —
  never cloud, never auto-published, adults-only enforced.

- **Command center (`node/command_center.py`, 0.5):** the app's
  front door — Mya at the center (world artwork, voice, briefing
  from real state, suggested next actions, NODE> prompt) with CETI
  systems panels around her (machines, jobs/approvals, models,
  cloud/Kaggle, renders/gallery, scheduler/heartbeat, QEMU workers,
  projects, ledger, links), each drilling into its screen. Unknown
  quota stays unknown; ledger lines read OK only when verified.
  Also generated as `terminal/command-center.html`.
- **JT pixel style LoRA (`loras/`, 0.5):** ships with the release
  for the MOSS uncensored stack (trigger `jtpixel`, stacked by
  default for Jero Terminal project renders, toggleable per job,
  recorded in gallery JSON sidecars). Artifact pending training
  completion; manifest hash filled from the real file, packaging
  (`tools/package_release.py`) verifies it and fails loud if
  missing.
- **Desktop system (0.3 provenance, carried into 0.4):** pywebview
  UI with DEC/SUN consoles in Jero Terminal world branding, local
  Heretic chat model, PocketTTS always on, MOSS render queue with a
  6 GB RTX preset, Kaggle private-run launcher, background worker,
  scheduled research, vector memory, QEMU test bench. `World/` is
  project workspace files, not the app. See `READ ME FIRST.txt`.
- **Voice (`node/voice.py`, 0.4.1):** PocketTTS Mya-03 resident,
  `tts_always_on` default true; spoken replies and material
  notifications through one queue with interrupt, mute, volume, VOX
  indicator; text always alongside.
- **Node identity (0.4.1):** `identity.dat` is the root; node id +
  fingerprint in the console, honest present/missing/invalid
  surfacing, everything signed.
- **Projects (`node/projects.py`, 0.4.1):** work Mya does here;
  Jero Terminal game first (plan chapters, render art, gallery).
- **Node approval layer (`node/`, new in 0.4):** signed job envelopes,
  approval tiers with caps, repo-directory transport, hash-chained
  ledger, planner stub, dry-run executor, machine registry, virtual
  terminals, image gallery sidecars. Python standard library only.

## Approval tiers

Every job is a signed envelope: proposer node id, job type, payload +
payload hash, cost estimate, expiry, nonce. Decisions are signed and
bound to the envelope hash. The executor refuses unsigned, expired,
replayed, wrong-tier, or untrusted-approver jobs.

| Tier | Who approves | Default scope (caps in `node/policy.json`) |
|---|---|---|
| auto | policy alone | render ≤32 images / ≤3 GPU-hours; research ≤60 min; free cloud ≤20k tokens; repeats of approved schedules |
| mya | Mya's signed decision | Kaggle launch ≤4 GPU-hours; render ≤128 images / ≤12 GPU-hours; free cloud ≤200k tokens; new/changed schedules; custom jobs |
| jero | Jero's signed decision only | publish, spend, destructive — always; anything over the caps above; any paid cloud route |

Over-cap work escalates; it is never silently approved. Approver trust
is fail-closed: `trusted_approvers` in `node/policy.json` lists the
node ids allowed to sign for each tier, and ships empty — only
auto-tier jobs run until Jero fills it in.

Job types: `render_batch`, `kaggle_launch`, `cloud_inference`,
`research`, `schedule`, `publish`, `spend`, `destructive`, `custom`.

## Cloud jobs (AMD / OpenRouter free / NVIDIA free)

`cloud_inference` is a first-class job type. The envelope names the
provider (`amd`, `openrouter`, `nvidia`) and model id explicitly —
the routes the desktop app already knows (OpenRouter `openrouter/free`,
NVIDIA hosted API with editable model id, AMD OpenAI-compatible
endpoint). There is **no automatic cloud fallback**: the executor
refuses a handler that reports a different provider or model than the
signed envelope names.

Free-tier cloud jobs are auto within 20k estimated tokens and
Mya-approve up to 200k; a paid route, an unconfirmed free route, or
anything over cap escalates to Jero-only, matching the no-paid-spend
rule. API keys never enter envelopes, decisions, or this repo: they
live in the laptop app's session fields / local untracked config, and
Mya-side approval never needs the key value.

## Virtual terminals, one per machine

Each machine registers a signed entry in `machines.json` (node id,
display name, role, capabilities, SUN/DEC theme, status) — bound to
its identity key, so no machine can impersonate another's terminal.
`python -m node.cli terminals` generates `terminal/index.html` plus a
read-only page per machine in the style of the live SUN terminal:
status, capabilities, that machine's jobs, recent decisions, results,
and the `regula_core: OK` / `block ledger: OK` lines. The terminal
approves and executes nothing; approvals stay signed decisions.

A new machine joins by: first run creates its `identity.dat` →
`python -m node.cli register --name "..." --role laptop-desktop
--theme sun --capabilities render,kaggle,cloud:nvidia,tts` → commit
`machines.json` → its terminal appears on the next generation.
Next step: a machine selector beside the DEC/SUN switch in the
desktop UI.

## Image gallery with JSON prompts

Every generated image gets a JSON sidecar (same basename, `.json`):
prompt, negative prompt, seed, model bundle + SHA-256, sampler
settings (size/CFG/steps), timestamp, machine node id, and the job
envelope hash when it came through the node layer.
`python -m node.cli gallery --directory Studio` generates a filterable
`gallery.html` showing each image with its JSON. Older Studio renders
without sidecars show as legacy/unknown — metadata is never invented.
Next step: write the sidecar inside the app's render path (capture the
seed, then record it beside the PNG) and surface the gallery in-app.

## Models: 9B heretic chat + MOSS image, swapping on 6 GB

Default local model is now **Qwen3.5-9B heretic Q4_K_M**
(`FadedRedStar/Qwen3.5-9B-heretic-GGUF` @ df0a5cba, Apache-2.0,
5,629,109,088 B, sha256 c3ec7fc0…; coder3101 heretic build,
refusals 10/100 / KL 0.1334 self-reported; verified against the
primary Hugging Face API 2026-12-26; optional Q8 mmproj for
vision). Residency modes: **full-VRAM** (all layers, 8k ctx, q8
KV, flash attention — fastest, tight) or **hybrid** (24 layers
GPU + rest in 16 GB RAM, 32k ctx — slower per token, long
memory). Speed is an estimate until the RTX laptop run measures
tok/s. Heretic 4B stays the explicit fast fallback; no silent
model switching — the route selector names the model.

**Swap orchestration** (`node/swap.py`): render batch → Mya
announces, chat model unloads, MOSS gets the full 6 GB, renders
batch under one cycle, chat model reloads warm after (chat demand
preempts the batch tail; failures surface and chat recovery is
attempted). WhatsApp/NODE status and the command-center hardware
panel show the loaded model and swapping state.

Pinned in `assets.json` with revision-locked URLs, sizes, and SHA-256:
Heretic 4B fallback `Qwen3-4B-heretic-Q4_K_M.gguf` (2.50 GB) and the
MOSS-Image-Uncensored Q8 bundle (diffusion 5.63 GB + Qwen3.5-9B
encoder 9.53 GB + tokenizer + VAE, ~15.5 GB; allow 25 GB free SSD).
Downloads are resumable and checksum-verified before use. The 6 GB
RTX preset renders 512×512, CFG 3, 30 steps, tiled VAE, 5.5 GiB
managed VRAM target (4.25 GiB in lower-memory mode), host weights
budgeted from free RAM. Known caveat: an already-downloaded file with
the right size is not re-hashed on later launches (guest assets are);
if generation misbehaves, delete that file under `runtime/` and let it
re-download and verify.

## How Mya connects through the node system

Mya (on her box) holds her own `identity.dat`; only her node id +
public key are registered on the laptop as a trusted approver:

```
# laptop, once: register Mya's public identity
python -m node.cli approver --role mya --node-id hub... --public-key <hex>
# Mya side: queue work into the laptop's queues
python -m node.cli queue render --prompt "jtpixel toronto terminal" --project jero-terminal --images 8
python -m node.cli queue kaggle --topic "style lora" --gpu-hours 2
python -m node.cli queue cloud --provider nvidia --task "draft chapter"
python -m node.cli queue worker --task "browse docs" --minutes 60
python -m node.cli queue schedule --when "daily 02:00" --goal "render batch"
python -m node.cli list
python -m node.cli approve <envelope_hash> --role mya --reason "within cap"
python -m node.cli results
```

Worked example: Mya queues a render batch (signed envelope in
`jobs/proposals/`, tier auto at 8 images) → laptop polls, executor
verifies signature/tier/approver → MOSS renders with the jtpixel
LoRA stacked → signed result in `jobs/results/` + gallery sidecars
→ Mya reads `results` and reports. Repo transport today;
envelopes are relay-ready without format changes.

Decisions land in `jobs/decisions/`; proposals in `jobs/proposals/`;
results in `jobs/results/`. The laptop polls by pulling the repo — no
inbound ports. Envelopes are transport-agnostic, so a relay can
replace the directories later without changing the signed formats.

## Running 24/7 on the laptop

The desktop worker (or `Background worker.cmd`) plus a poll loop:
pull, `python -m node.cli poll-once`, commit results, repeat. Jobs
wait while the laptop sleeps or is off and resume after; in-flight
work may restart after interruption, and nonce replay protection
prevents double execution of a completed envelope. No hidden service
is installed by 0.4; a login task is a later, explicit step.

## Security rules

- `identity.dat` is a raw 32-byte private key. Never commit it, paste
  it into chat, or upload it anywhere. It is gitignored, as are
  `runtime/`, `.env*`, `desktop.json`, and the sqlite stores.
- Publish, spend, and destructive jobs are Jero-only, always.
- Cloud/Kaggle keys stay on the laptop, session-only or local
  untracked config. Envelopes carrying secret-shaped fields are
  refused at creation.
- The planner is a deterministic template stub. It decomposes a
  structured goal into a job graph; it does not approve its own work,
  and no parity with a hosted agent is claimed.

## Honest status

0.4 preview. The desktop app is the 0.3 build carried forward;
Windows startup, RTX execution, full MOSS renders, generated speech,
and live node sync still need proof on the target laptop (see the
first-run checklist in `CHANGELOG.md`). Node-layer handlers are
dry-run interfaces to the app functions in this pass — no real Kaggle
launch or live cloud call happens through the node layer yet. Tests:
`python -m unittest discover tests`.

## JT-98 console style (0.4 rebuild)

Every surface wears Jero's SUN terminal language
(ceti.darknet.ca/terminals/sun): JT-98 NODE CONSOLE header, light
grey bezel, teal screen, boxed banner, NODE> prompt,
PWR/CPU/RX/VOX/ERR lights, POWER, KEYBOARD // INPUT DECK. Mya lives
inside: presence remarks come from real state (node identity,
queued jobs, pending approvals, ledger height, voice state).
Nothing is simulated; unwired links read not paired / not
connected. Console commands
(help/status/jobs/approvals/ledger/gallery/projects/voice/workers/whoami) are
read-only; approvals and worker kills are signed decisions, never
console commands. The desktop app defaults to SUN with the JT-98
header, lights, and Mya presence line.

## Scheduler, heartbeat, harness

- **Scheduler** (`node/scheduler.py`, real): persisted
  interval/daily/weekly schedules, next-run computation, missed runs
  collapse to one catch-up. Schedule create/change/delete is a
  Mya-tier signed job; due schedules propose normal signed envelopes.
- **Heartbeat** (`node/heartbeat.py`, real): default 30 min;
  pending approvals, job health, schedules due, ledger verify, disk.
  Quiet when healthy, surfaces material changes, terminal shows
  alive/stale. Checklist in `HEARTBEAT.md`.
- **Harness** (`node/harness.py`, skeleton): wake loads `AGENT.md`,
  `MEMORY.md`, `HEARTBEAT.md`, beats, plans, proposes signed jobs,
  executes only through the approval-gated executor. Tool registry:
  render, kaggle, cloud_inference, research, schedule, drive_sync,
  whatsapp_notify. Dry-run capable; no autonomy beyond the tiers.
- **Standing files:** `AGENT.md` (identity, tiers, tool/memory/key
  rules), `MEMORY.md` template + `memory/YYYY-MM-DD.md` daily notes.

## WhatsApp control + QR pairing

Message Mya to chat, "make an image of X" (signed render proposal,
reply carries image + JSON sidecar summary), "plan ..." (planner,
game template included), send an image (Gemma vision), or
status/briefing/pending/approve/reject/confirm/pause/resume/kill,
queue render|kaggle|cloud|worker|research, schedule, gallery,
model switch, voice on/off (`help` lists everything). Only Jero's
registered number may stage intents; strangers are refused. A
WhatsApp message never signs or executes by itself — jobs become
signed proposals, approvals signed decisions, tiers unchanged.
Protected/Jero-tier actions (publish/spend/destructive/merge)
can never be signed from WhatsApp — approve stages a local-owner
review and confirm signs nothing; final approval happens locally
in the app. Rejections are recorded signed decisions and block
execution.

Route picked by Jero (2026-12-26): **linked-device bridge, QR scan,
his number** — wired in 0.5.1. `bridge/whatsapp/bridge.mjs` runs
Baileys 6.7.18 (pinned, lockfile committed; pure WebSocket protocol,
no headless Chrome — whatsapp-web.js was rejected for the Chromium
download/RAM/brittleness) under a private Node 22.14.0 that
`Install WhatsApp.cmd` installs hash-verified into `runtime/node`
— no global installs. Core setup does not require it, and a
WhatsApp dependency failure can no longer block local chat.
`node/wa_bridge.py` supervises it (pairing states, reconnect/backoff,
logout/unpair); `node/wa_control.py` handles messages (allowlist =
paired number self-chat + explicit allowlist, strangers silent by
default, reply marker + sent-id tracking so self-chat never loops,
rate-limited human-pace replies). Session auth state lives only in
`runtime/whatsapp-session/` (gitignored); back it up privately with
identity.dat or re-scan after a wipe — never commit or share it.

Pairing (Jero, once): start the app → Connections → WhatsApp →
**Start bridge** → on the phone, WhatsApp → Settings → Linked
devices → Link a device → scan the QR in the app. State goes
awaiting scan → paired (masked number shown); after that the bridge
auto-reconnects on app launch and you command Mya by messaging
yourself. Approvals sign only if the laptop identity is registered
in `trusted_approvers` (fail closed, plain reply otherwise);
publish/spend/destructive always need the confirm step.

**Ban risk, plainly:** linked-device automation is unofficial.
WhatsApp can flag or ban a number used this way, and this is Jero's
own number. Mitigations in place: allowlist-only, paced replies,
per-minute cap, no bulk/broadcast features. The official Business/
Cloud API route remains the fallback if the number is ever flagged.

## Google Drive sync

Interface + plan logic (`node/drive_sync.py`): Studio results and
sidecars up to a Drive folder, envelopes/results optionally mirrored.
Studio local-wins; ledger append-only (divergence is a conflict,
never a silent merge); hash-immutable job files conflict on mismatch.
OAuth is done on the laptop by Jero; tokens never enter the repo or
envelopes. Not paired yet — sync refuses plainly until then.

## Gemma vision

Model roster (`node/models.py`): Qwen3.5-9B heretic default, Heretic 4B fallback, **Gemma 3 4B
vision** chat + image input, MOSS images, EmbeddingGemma memory.
Gemma pin verified 2026-12-26 against the primary Hugging Face API
(ggml-org/gemma-3-4b-it-GGUF @ d0976223, license: gemma):
`gemma-3-4b-it-Q4_K_M.gguf` 2,489,757,856 B sha256 882e8d2d… plus
`mmproj-model-f16.gguf` 851,251,104 B sha256 8c0fb064…, both in
`assets.json`. Fits the 6 GB RTX at modest context. Download +
first vision reply (`--mmproj`) are laptop checklist items.

## QEMU worker agents

Job type `qemu_worker`: task, vCPUs (1-2 in Mya tier), RAM cap,
time budget minutes or unlimited, explicit model (local
Heretic/Gemma or cloud amd/openrouter/nvidia, no silent switch),
browsing flag, domains. Guest profile is separate from the test
bench: outbound-only user networking (no inbound/hostfwd), no host
shares, no host credentials in guest, fresh disposable disk, caps
via `-smp`/`-m`, host watchdog for the budget. Unlimited = Jero-only
with a 24h safety ceiling forcing re-approval (Jero-changeable).
Login/purchase/publish from a guest is Jero-only and pauses to ask.
Trace + JSON sidecar record steps/outcome. Envelope, policy tiers,
watchdog, flags, trace, and workers page are real and tested; the
guest image (Chromium + agent loop) and live browsing proof are
laptop checklist items. Workers can be scheduled like other jobs.


## Maximising the RTX 3060 6 GB + 16 GB RAM (`node/hardware.py`)

Budgets per workload (Heretic, Gemma vision, MOSS render,
EmbeddingGemma CPU, PocketTTS CPU), residency/eviction policy
(render preempts chat with notice; chat never kills a render),
queue packing (renders batch under one MOSS load, cloud/CPU jobs
backfill, chat after), RAM headroom guard, presets balanced /
render-max / chat-max. Command center hardware panel shows real
nvidia-smi/RAM readings when probes are available, budget estimates
labelled estimates otherwise. Live readings prove on the laptop.
