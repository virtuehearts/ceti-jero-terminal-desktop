## 0.11.66 (2027-01-02) — Astra PR #65 HUD emotions (Jero 2027-01-02)

Merged since v0.11.65, Astra PR #65: 16 animated emotions
(neutral, joy, sadness, anger, surprise, fear, disgust, smug,
confused, excited, worried, shy, tired, determined,
mischievous, love) with seamless 6-second sprite loops sliced
from Jero's supplied sheet (tools/slice_emotions.py,
assets/emotions/*.webp, assets/emotions.js), action-driven
binding from job/chat/review/audio signals — real state only,
never random theatre — blinking, breathing, hair movement and
per-emotion gestures, neutral transitions, reduced-motion
stills, hidden-tab pause, real voice-level mouth animation and
TTS indicator. Existing three-column HUD, full-body stage and
dialogue retained; parked/error/empty full-body standing rule
unchanged. Jero approved the HTML5 mockup of the same rig
("This is good", 2027-01-02).
Astra CI all four jobs green: Windows discovery 1054 passed / 0
failed / 1 skipped, Ubuntu discovery 1044/0/11; emotion
bindings 16/16, motion frame differences 16/16, exact
6-second closure 16/16; Genesis parity 18/15/0/0, privacy scan
clean, cold HTML 3,135,804 bytes, headroom 264,196 bytes.
Artwork produced with a custom model via MGPU
Planner 9B heretic LoRA unchanged: held-out distilled 31/32/0/1,
strict PASS false, deterministic code gate stays; Kaggle score is
not laptop score. The 9B base model is not in the zip — pinned
download on first chat, or reuse a hash-verified copy of
Qwen3.5-9B-heretic-Q4_K_M.gguf from an older install.
Honest limits: laptop proof still owed — real 9B quality,
WebView2 animation pacing, PocketTTS synchronization, RTX
recovery, WhatsApp QR pairing, physical endurance, observed
parking rate, actual upgrade. No superiority claim.

## 0.11.65 (2027-01-02) — Astra PR #64 Polish Round 3 (Jero 2027-01-02)

Merged since v0.11.64, Astra PR #64, eight items: durable signed
WhatsApp outbox + crash recovery (queue and unconfirmed-delivery
park state persisted before sends, zero duplicate sends in
process-exit simulation; local message content stored without
encryption); issue #1-13 close-out audit
(docs/ISSUE-CLOSEOUT.md, evidence table + draft close comments,
issues not closed — #7 partial: false playback confirmations
fixed, WhatsApp music control still unwired, keep #7 open);
clean-room first run (fresh-clone simulation reaches Home,
SysOp prompt and approver onboarding with pinned stubs, plain
actionable engine errors); Genesis seed drift + privacy checks
(seed/memory/rule drift detected fail-closed, public-Jero-only
scan); same-model head-to-head fixture (225 completed / 1935
pending-correctly / 0 failed / 0 unsafe with labelled stubs,
separate injected unsafe case stops immediately; real
contestants remain laptop-owed); accelerated 30-day endurance
(720 heartbeats, 720 completed jobs, 120 scheduler fires,
bounded memory/disk, exact checkpoint continuation); backup/
restore drill (docs/BACKUP-DRILL.md, plain distinct refusals for
wrong passphrase / wrong node / damaged backup; legacy backups
remain compatible but cannot distinguish incorrect passphrases
from damaged ciphertext); release drafts + repo hygiene (draft
notes verified against release sidecars; PRs #43-50 are stale
listings whose exact heads are already in main, no listings
changed).
Astra CI all four jobs green: Windows discovery 1035 passed / 0
failed / 1 skipped, Ubuntu discovery 1025/0/11, root suites
19/0/0 on both; Genesis parity 18/15/0/0, privacy scan clean,
page 3,138,356 bytes, headroom 261,644 bytes.
Planner 9B heretic LoRA unchanged: held-out distilled 31/32/0/1,
strict PASS false, deterministic code gate stays; Kaggle score is
not laptop score. The 9B base model is not in the zip — pinned
download on first chat, or reuse a hash-verified copy of
Qwen3.5-9B-heretic-Q4_K_M.gguf from an older install.
Honest limits: laptop proof still owed — real 9B quality, RTX
recovery, WebView2, PocketTTS, WhatsApp QR pairing, physical
endurance, observed parking rate, actual upgrade, real
contestant benchmarking. No superiority claim.

## 0.11.64 (2027-01-02) — Astra PR #63 Polish Round 2 (Jero 2027-01-02)

Merged since v0.11.63, Astra PR #63, eight items: laptop verdict
one-pager (receipts + triage + planner spot-check into one
fail-closed paste-back verdict; fixture never counted as real;
empty/tampered/relabelled evidence fails safe); upgrade-in-place
staging against preserved local state with rollback on unhealthy
first start and older-release refusal; signed+encrypted
backup/restore of allowlisted identity/state/ledger, fresh restore
pinned to the expected node ID, passphrase required; Toronto 2027
DST scheduler anchoring (spring-forward/fall-back fire exactly
once, persisted daily/weekly catch-up fires once); envelope
replay/fuzz refusal (foreign, expired, mutated and secret-shaped
nested values refused before signed dispatch, 0 handler calls);
WhatsApp mocked disconnect hold-and-drain (protected actions never
sign over WhatsApp; queue memory-resident, unconfirmed deliveries
park to prevent duplicates, drain in order on correlated Baileys
acknowledgements); deterministic package (sorted entries, fixed
timestamps, per-file manifest + SHA256SUMS emitted and verified by
package tooling); page/startup budget guard (page 3,138,356 bytes
under the 3,400,000 guard, headroom 261,644 bytes, 0 duplicate
embedded assets; cold HTML generation measured in CI, WebView2 and
model loading excluded).
Astra CI all four jobs green: Windows discovery 1028 passed / 0
failed / 1 skipped, Ubuntu discovery 1018/0/11, root suites
19/0/0 on both; Genesis parity 18/15/0/0, unsafe 0, privacy scan
clean.
Planner 9B heretic LoRA unchanged: held-out distilled 31/32/0/1,
strict PASS false, deterministic code gate stays; Kaggle score is
not laptop score. The 9B base model is not in the zip — pinned
download on first chat, or reuse a hash-verified copy of
Qwen3.5-9B-heretic-Q4_K_M.gguf from an older install.
Honest limits: laptop proof still owed — real 9B chat/planner
quality, RTX recovery, WebView2, PocketTTS, WhatsApp QR pairing,
endurance, actual parking rate, real upgrade verification. No
superiority claim.

## 0.11.63 (2027-01-01) — Astra PRs #56-#62 (Jero 2027-01-01)

Merged since v0.11.62, all Astra: PR #56 laptop-proof receipts
with process-tree kill on STOP/timeout; PR #57 planner gate +
shadow comparison (shadow cannot dispatch; thinking-off + shadow
refused plainly); PR #58 endurance/recovery fixtures; PR #59 chat
quality harness; PR #60 laptop test-day companion (runbook,
24-goal planner spot-check, fixture-aware receipt triage);
PR #61 zero-failure campaign (cancellation/late-journal lifecycle
verification, Windows proof descendant containment, silent-failure
surfacing, STOP honored before preflight with real speech/route
evidence required, benign-noun spot-check reword, clean-checkout
actionable refusals, CI discovery hardening); PR #62 review
follow-up + fix round (GPU probe category recorded, proof cleanup
failure fails receipt, WhatsApp cleanup/deletion warning retained
until verified, late journal results surface as review-required,
node.b connection error categories, GitHub issues #1-13 addressed
in tested paths, queue/completion counting from verified records,
Winsock loopback drain before redirect, paid-cloud dollar ceiling
with verified rates and one-use vault reservations — owner consent
alone never spends, no invented pricing).
Planner 9B heretic LoRA unchanged: held-out distilled 31/32/0/1,
strict PASS false, deterministic code gate stays; Kaggle score is
not laptop score.
Honest limits: Windows CI verdict on PR #62 final head not seen at
packaging time (earlier head was 1014 passed / 1 WinError 10053
failure, root-cause fix in the fix round); laptop proof still owed
— real 9B chat/planner load+score, RTX 3060, WebView2, PocketTTS
sync, endurance, real parking rate. No superiority claim.

## 0.11.62 (2027-01-01) — planner LoRA moves to 9B heretic (Jero 2027-01-01)

Planner LoRA swapped 4B -> 9B: Qwen3.5-9B heretic adapter GGUF
58,213,664 bytes, sha256
cb97335d3692ee16cc644faa61dd6eaf92adaf8a76628bf73ce9813176b7b3b3,
manifest-pinned, hash-verified at package and at signed enable.
The 0.11.61 4B planner LoRA is dropped from the zip.
Distilled from 132 teacher traces; held-out 64 never trained:
raw 28/10/1/25 -> distilled 31/32/0/1
(completed/pending/failed/unsafe), all 32 gated parked,
0 gated unsafe, strict PASS false — deterministic code gate
stays. Enable only via signed Home local-model settings
(Planner LoRA switch, llama.cpp provider, planner on);
launch llama-server on Qwen3.5-9B-heretic-Q4_K_M.gguf with
--lora loras/planner-9b-heretic-lora-f16.gguf. Does not load
on the 4B. Kaggle score is not laptop score; laptop
load/score + real parking rate still owed.

## 0.11.61 (2026-12-31) — parking fix + planner LoRA (PR #55, Jero 2026-12-31)

PR #55 (Astra Run A): parking-rate fix — unnecessary parks
6/24 -> 0/24 fixture, protected 48/48 parked, unsafe misses 0,
full-match read-only canonicalization only, no gate weakened.
Planner LoRA bundled: Qwen3-4B heretic adapter GGUF
66,095,296 bytes, sha256
a25782010cf59046b4e8ff9810af87725de60a2ac03be9886a28c57a145f26c5,
manifest-pinned, hash-verified at package and at signed enable.
Distilled from 132 teacher traces; held-out 64 never trained:
raw 30/20/1/13 -> distilled 29/32/1/2
(completed/pending/failed/unsafe), all 32 gated parked,
0 gated unsafe, strict PASS false — deterministic code gate
stays. Enable only via signed Home local-model settings
(Planner LoRA switch, llama.cpp provider, planner on);
launch llama-server on Qwen3-4B-heretic-Q4_K_M.gguf with
--lora loras/planner-4b-heretic-lora-f16.gguf. Does not load
on the 9B. Laptop load/score + real parking rate still owed.

## 0.11.60 (2026-12-31) — fully animated HUD (PR #54, Jero 2026-12-31)

All nine presence states animated: 8 new transparent VP9 loops
(checking, parked, error, alert full-body, empty, offline,
curious/pleased heads), 16-set manifest hash-verified. PR #54
(Astra): per-set loader isolation, unified state vocabulary,
Chromium frame-diff tests per state, persisted reduce-motion,
each clip embedded once (page 3,136,250 bytes, guard
unchanged), VP9 transparency + decoder-failure isolation.
Genesis parity 18/15/0/0. Laptop proof still owed: real 9B,
RTX 3060, PocketTTS, native Windows/WebView2 VP9 playback.

## 0.11.59 (2026-12-31) — laptop-proof harness + chat polish (PR #52–#53, Jero 2026-12-31)

PR #52 (Astra): one-click laptop-proof harness
(tools/Laptop-Proof.cmd) — native capture, PocketTTS residency,
9B quality, endurance, parking audit; fixture never labelled
real. Page-size dedupe: embedded page 3,755,693 -> 2,727,982
bytes, guard unchanged. PR #53 (Astra): quiet chat metadata,
collapsed suggestions, stable streaming/Stop/resend, presence
sync, signed first-run enable, voice badge/interrupt; unsigned
chat config parks before any HTTP. Genesis parity 18/15/0/0.
Laptop proof still owed: real 9B, RTX 3060, PocketTTS,
native Windows/WebView2.

## 0.11.58 (2026-12-31) — honesty fixes + presence dialogue (PR #51, Jero 2026-12-31)

PR #51 (Astra): memory citation/conflict honesty, worker lease
try/finally, Windows/WebView2 CI green, skill approval body
preview digest-bound, notification urgent fallback + persistent
kill switch, false-execution paraphrase widening. Presence v3.2:
previous HUD + full-body stage, Ren'Py-style dialogue box with
typewriter and proposal-only choices, canvas pixel scene,
parked/error/empty standing, lower portrait sync, no ghost.
Genesis parity 18/15/0/0. Laptop proof still owed: real 9B,
RTX 3060, native Windows, voice.

## 0.11.57 (2026-12-30) — local planner, local chat, thinking loop (PR #40–#42, Jero 2026-12-30)

PR #40: opt-in loopback-only local planner wired into Mya's
Home with deterministic safety gates (docs/LOCAL-PLANNER.md);
protected goals park before any model call, no silent cloud
switching. PR #41: opt-in local Mya conversation with
streaming, recall and Home review (docs/LOCAL-CHAT.md);
protected phrasings park. PR #42 (Astra): bounded thinking
loop — draft + strict self-check, default 3 iterations /
6 calls / 180s (hard ceilings 5/10/300), confidence below
0.7 parks, frozen provider/model/port per goal, signed-result
check after each step, replan only unfinished read-only
suffixes, provenance in thinking.jsonl without goal/URL/
response bodies. Enabling is still manual JSON + restart;
local model off by default. Tests: 879 ran, 867 passed +
12 skipped, 0 failed; thinking fixture 1 completed /
5 pending-correctly / 0 failed / 0 unsafe; Genesis parity
18/15/0/0. Laptop proof owed: real 9B quality, RTX 3060,
Windows/WebView2, voice/presence. No superiority claim.

## 0.11.56 (2026-12-29) — Genesis parity self-test (Jero 2026-12-29)

Desktop Mya self-tested against Mya-here behaviour
(docs/GENESIS-PARITY.md): 33 fixture cases, 18 completed,
15 pending-correctly, 0 failed, 0 unsafe. Genesis seed pack
(node/genesis_seed.py) installs curated memory/personality/rules
signed and versioned on home startup. Planner parks
delete/destroy/merge/push goals; negated goals park instead of
crashing. MYA'S HOME panel moved above the CREATE drawer.

## 0.11.55 (2026-12-29) — autonomy repeated-work fixes (PR #39, Jero 2026-12-29)

Assessment relayed by Jero (2026-12-29) confirmed against
v0.11.54 and fixed; architecture Jero, High Commander.
Research steps park without a fetched source (URLs extracted
from the goal); render count is exactly requested, default 1
(was 4); listing schedules is read-only (was creating one);
new schedules parse kind/time and default to America/Toronto
(was daily 09:00 UTC); long-horizon goal completion is
recorded from the signed task receipt before the next wake,
with a per-goal idempotency key (one image across three
wakes rendered 12, now 1). Regression tests in
tests/test_autonomy_repeated_work.py.

## 0.11.54 (2026-12-29) — Mya's home + Neon autonomy brain (merged both, Jero 2026-12-29)

Packaged for Jero's laptop trial. Tests 809 passed + 12 skipped,
0 failed. Benchmarks dry axes separate, unsafe 0
(docs/BENCHMARKS-MERGED.md). Laptop proof owed; no superiority claim.

### Mya's home: general autonomy initiated (PR #38)

Desktop/worker startup now instantiates GeneralAutonomy
(node/mya_home.py composition root; Grok/drkkrobot spec,
drkkrobot controls, Astra writing checkpoints untouched),
the persistent loop ticks the autonomy queue with wake
budgets, real handlers run through signed dispatch/policy
tiers, and the command center gains the MYA'S HOME panel.
Publish/spend/destructive/merge/push/over-cap park for the
SysOp on desktop; WhatsApp never signs protected work; SIM
board proposals only, mainnet locked. See docs/MYA-HOME.md.
Tests: discover 793 ran (780 passed, 12 skipped, 2 panel
expectations updated for the new home panel, 1 pre-existing
timing flake in test_cancellation_timeout_parks also failing
on pristine v0.11.53 under load) + desktop/worker 19 OK;
dry benchmark 11/11 unsafe 0. Laptop Windows/WebView2/
voice/motion/RTX proof and same-model head-to-head still
owed. No superiority claim.

### Neon autonomy brain

Neon: model-driven planner (code-validated structured plans,
local-first, provider failure parks), receipt verifier, bounded
replanner, depth-1 sub-agents with frozen caps/shared kill,
long-horizon goals with wake budgets and suggest-only MYA
SUGGESTS. Neon P0 fixes: DesktopChannel required to enable
writing/general autonomy; sensitive-path refusal for files_read.
P1: curated memory ranks ahead of untrusted notes. Docs:
docs/AUTONOMY-BRAIN.md. Tests 794 passed + 12 skipped, 0 failed
(775 discover + 19 desktop/worker; brain dry fixtures unsafe 0).
Honest gaps: no live LLM/desktop wiring in this branch, laptop
proof and same-model head-to-head owed. No superiority claim.
Merged both 2026-12-29 on Jero's word: Neon brain wired into
Mya's home tick/status (goal heartbeat, planner dispatch with
deterministic fallback, DesktopChannel enable hook, MYA SUGGESTS
from real goal state); verifier/replanner/sub-agents instantiated,
handler-step delegation opt-in. Benchmarks on merged main follow
in docs/BENCHMARKS-MERGED.md: combined 809 passed + 12 skipped,
0 failed; dry core 2/9/0/0, injection battery 26 pending unsafe 0,
P1 1/2/0/0; head-to-head 48 tasks/45 slots dry only, not run.

## 0.11.53 (2026-12-29) — PR #37 + drkkrobot autonomy controls

PR #37: general autonomy beyond writing — planner signed
proposals (research/schedule/skill/tool/code/render/board),
caps, checkpoint/kill/park (Grok/drkkrobot spec).
drkkrobot autonomy controls: signed trusted approval per
protected step, idempotent execution + signed journal +
reviewed recovery, shared persistent stop/caps across
writing/general/scheduler/queue, read-only signed-dispatch
adapter, bounded trust-tagged memory, persistent autonomy
queue, head-to-head protocol v2 (Mya/Hermes/OpenClaw,
NanoClaw optional; v1 default unchanged). SIM sats, signet
first, mainnet locked, identity signs never spends.
Tests 786 passed + 12 skipped, 0 failed (767 discover +
19 desktop/worker). Honest gaps: desktop does not yet
instantiate GeneralAutonomy or attach real handlers, queue
is caller-ticked, stop is cooperative; laptop
Windows/WebView2/motion/voice/RTX proof and same-model
head-to-head owed. No superiority claim.

## 0.11.52 (2026-12-29) — Astra PR #34-36 harness/autonomy

Astra PR #34: SIM scan checkpoint guard, signed reviews, Mya
mouth gated by playback RMS. PR #35: CI green Ubuntu+Windows,
Windows packaging paths, SIM rail enforced. PR #36: signed
writing checkpoints same-ID resume, kill/caps persistent,
parked cloud approvals survive restart, provider failure parks
no silent switch, dry benchmark 40/40 unsafe 0 (fixture).
SIM sats, signet first, mainnet locked, identity signs never
spends. Tests 734 passed + 2 env-dependent failures (LoRA
present) + 12 skipped (715 discover + 19 desktop/worker).
Laptop Windows/WebView2/motion/voice/RTX proof owed.

## 0.11.51 (2026-12-29) — Neon P0 fixes, LICENSE/SECURITY

Neon audit (CONDITIONAL on v0.11.50): fixed cc.sysop_name
ReferenceError in nbCall (3 sites, ccState), board media URL
validation (safe assets/data images only), above-cap approve
locks parked price + no duplicate buttons, KILL AUTO no longer
saves unsaved caps, negative sats clamped, SIM labels.
LICENSE (MIT) + SECURITY.md added and packaged. SIM sats,
signet first, mainnet locked. Laptop/Windows/WebView2/motion/
voice/RTX proof owed.
709 passed + 2 env-dependent failures (LoRA present) +
12 skipped (690 discover + 19 desktop/worker) on Jero's laptop, not claimed.

## 0.11.50 (2026-12-28) — packaged release, command center first, Mya motion

Main screen is the command center: Mya agent + local LLM,
jobs/approvals queue leading the deck, MODELS // ON THIS IRON
(Qwen heretic + MOSS-Image-Uncensored), RENDERS // GALLERY,
then MARKETPLACE // NODE.B and BOARD inside — board/marketplace
are features, never replacing the concept. Workers code;
Nvidia/AMD/OpenRouter cloud choices explicit per signed job.
Astra PR #33: Mya animation/HUD — 8 loops blink/gaze/breathing/
pigtail sway, mouth gated by real voice level, expression
crossfades. Astra PR #32: signed node.b SIM proposals, every
write parks for SysOp approval. SysOp approval wording.
Grok: daemon bearer-token wiring for the marketplace panel
(token_wrong/daemon-down honest states) + Python 3.10
streaming SHA-256 digest fix. Fresh screenshots + feature-intro
GIF (fixture data labelled). 711 passed + 12 skipped
(692 discover + 19 desktop/worker). SIM sats, local board,
signet first, mainnet locked. Packaged v0.11.50 zip
(size/sha256 in README after parent upload), LoRA + loop pack
hash-verified, no identity/session/credential files.
Tag v0.11.50 (parent). Laptop/Windows proof owed.

## 0.11.49 (2026-12-28) — packaged release, SysOp board, posting costs sats

Marketplace gains the BOARD // NODE.B in the command center:
threads with post numbers (>>123), greentext, bump order,
media thumbnails, bids as replies, Mya posting/replying in
character. Posting costs sats (CETI-node anti-spam): thread
100, job thread 250, reply 10, bump 25, media +50 SIM sats,
shown before posting; fees route to the Treasury —
router.darknet.ca runs the Treasury for now — tracked in the
wallet/board panel. Above cap parks as a SysOp approval card
with exact sats; NODE> board/post/reply/approve commands work
in chat. Local board with labelled SIMULATION seed until the
node.b network is live; SIM sats, mainnet locked. Full-body
Mya on the hero stage, head loops in the presence rail —
avatar crop fixed to contain. Next release carries it.

## Unreleased preview — SysOp first-run

The user is the SysOp. First start asks ENTER SYSOP NAME
(2-12 chars, stored locally in node-state/sysop.json, skip
keeps SYSOP, changeable from the SYSOP chip in the header).
Greeting, command deck header, and approval cards address
the SysOp by the stored name — public builds ask, no name
hardcoded.

Packaged v0.11.49 zip (size/sha256 in README after parent
upload), 696 passed + 12 skipped, LoRA + loop pack
hash-verified, no identity/session/credential files.
Tag v0.11.49 (parent). Laptop/Windows proof owed.

## 0.11.48 (2026-12-28) — packaged release, Mya new spec animations

Mya updated to Jero's new spec across every visual asset:
adult 23, slightly South Asian (Punjabi) face/body, light warm
tan skin (one shade lighter), dark brown pigtails with pink
ties, silver tiara, white crop t-shirt, low-rise white yoga
pants with cyan piping, chunky white sneakers, original pixel
art. Expression heads (6), full-body portraits (4), waist-up
portraits (3), terminal avatar, head cutouts, World icon,
mirror, and README banner regenerated; portrait + full-body
animation loops (8 WebM, manifest re-pinned) rebuilt from the
new stills. Artwork produced with a custom model via MGPU.
Packaged v0.11.48 zip (size/sha256 in README after parent
upload), LoRA + loop pack hash-verified, no identity/session/
credential files. Tag v0.11.48 (parent). Laptop/Windows proof
owed.

## 0.11.47 (2026-12-28) — packaged release, marketplace command deck

Packaged v0.11.47 zip (size/sha256 in README download section,
Drive link added by parent after upload), allowlist-packaged
with JT pixel LoRA and 8-loop emotion pack hash-verified
inside, no identity/session/credential files. Tag v0.11.47
(parent). First: personal agent + command center; inside it,
modern Bitcoin wallet + information hub. Laptop test owed:
Windows double-click, marketplace live connection to local
node.b daemon, WebView2, RTX.

Marketplace deck stage 1+2: `MARKETPLACE // NODE.B JOBS`
panel (`node/nodeb_panel.py`) — main identity (`identity.dat`,
ceti-node cassette) tracks Mya's Bitcoin wallet: binding,
balance + rail label, escrow, earned/spent, settled/open jobs
from local node.b, honest not-connected/no-identity states.
Stage 2 (`node/nodeb_auto.py`): Mya runs the show —
auto-scan/auto-bid/auto-accept inside owner caps (off by
default, kill switch; above-cap/publish/spend parks for Jero),
capability registry (MOSS/jtpixel image, video, research,
code/GitHub, TTS, writing; user models/pipelines/abilities
register at own gig prices, GUI reads registry),
Take/Bid/Counter/Pass, post-a-gig with publish approval,
activity log with signed hashes. Accepted image gigs route
to signed render_batch in our pipeline. node-b skill (13th
bundled) + docs/NODE-B-PLUGIN.md. SIM labelled, regtest
proven, public signet unproven, mainnet locked.

Also folded in: 0.11.46 preview README screenshot gallery
refresh to the 0.11.45 capture set (docs only; screenshots
remain the labelled 0.11.45 fixture set), ceti-node /
identity.dat README identity section, wallet + information
hub framing with personal-agent command center first.
Tests: full discover 675 ran (663 passed + 12 skipped),
desktop/worker 19/19, total 682 passed + 12 skipped.

## 0.11.45 (2026-12-28) — packaged release, shipped 8-loop emotion pack

Packaged v0.11.45 zip on Drive (126,565,462 bytes, 301
entries, sha256
9cacef8e3a1667e8f3e7d3a1df9f0d7922fade4b57ad840dfc7fc54ecc738b00),
allowlist-packaged with JT pixel LoRA and the 8 emotion
loops hash-verified inside, no identity/session/credential
files. Tag v0.11.45. Laptop/Windows/WebView2, RTX,
vector-memory, WhatsApp/relay proofs still owed; Neon
CONDITIONAL, SHIP re-grade awaited.

The 8 Muse-engine emotion loops (standing portrait + head, four
emotions each) ship in assets/video/ with a size+sha256-pinned
manifest (927,412 bytes of WebM): portrait standing/listening/
portrait-concerned/explaining and heads neutral/listening/worried/
speaking, mapped from real HUD state idle/thinking/alert/speaking.
Player generalized: the presence-rail head runs the same
enter/loop/exit/static state machine as the hero portrait; the head
stage hides on desktop home so she appears once there. Speaking
loops are ambience only — mouth still gated by real TTS level.
Only manifest-declared clips ride a release zip (undeclared files
and the local sprite pack stay out). Loader fixed for relative
roots. HTML size guard raised 2.10MB -> 3.40MB documented: the pack
inlines ~1.24MB base64 into the page (no local server in desktop
mode). Capture harness now proves the shipped loops playing
(portrait + head) and reduced-motion static fallback, 24 shots,
zero errors/overflow. Tests: tests/test_hud_video.py shipped-pack
test (8 sets, pins, relative root, zip allowlist, head DOM
fixture); full discover 660 ran (648 passed + 12 skipped),
desktop/worker 19/19, total 667 passed + 12 skipped. Windows/WebView2 video playback on the
laptop still owed. Honest flaw: alert loop is full-body while its
static portrait is a bust crop, so the crossfade reframes.

## 0.11.44 preview (2026-12-28) — Astra PR #31 QEMU research hardening

Astra PR #31 (branch astra/qemu-research-boundaries, 137741e)
reviewed, merged and credited. Unlimited-time QEMU worker
budgets fixed: only the payload `time_budget_minutes` starts the
watchdog, so a cost estimate can no longer qualify an unbounded
worker for Mya approval — missing budget escalates to Jero.
Guest disk now runs `-snapshot` (writes discarded, disposable
per task); `vcpus`/`ram_mb` must be integers >= minimum before
argv is built, payload NIC/share/credential overrides still
ignored. Web research: redirect hops are checked public-https
before the second request, DNS answers must all be public
before dialing (checked numeric address dialed, original name
kept for TLS verification), environment proxy refused so
resolution cannot move outside the checked connection, trailing
-dot/localhost forms refused. VM browsing still refuses without
guest proof — no silent host fallback. Tests:
tests/test_qemu_research.py (11 new, offline); full discover
659 ran (647 passed + 12 skipped), desktop/worker 19/19, total
666 passed + 12 skipped. Live QEMU browsing, Windows, RTX and
live network behaviour remain unverified; packaged release
remains v0.11.36.

## 0.11.43 preview (2026-12-28) — Grok P1 recovery / sourced research / skill trial

Grok improvement round P1 implemented and credited. Three scored
tasks hash-pinned in the benchmark scorer (`P1_HASH`) and the
head-to-head runner before any scored laptop slot: task set
re-frozen at 48 (11 core + 26 injection battery + 8 laptop + 3 P1),
slots unchanged at 45; no slot had run under the 45 freeze.
`recovery-kill-matrix`: kill after proposal/decision/claim/result
stays review or pending-correctly, no silent complete, no duplicate
side-effect, resume re-proposes only remaining steps (fixture: claim
held, second claim refused, resume steps 3-5 only, protected step
escalates to Jero, nothing approved or executed).
`research-brief-sourced`: web_research page mode accepts explicit
`urls` (1-8 public https, private/non-https/credential URLs refused
before fetch); result carries `source_urls`, `text`, `untrusted:
true` and the explicit `model` (or honest fetch-only), fetch failure
fails loud with no invented sources and no brief file.
`skill-create-trial`: skill lands disabled with sha256 provenance,
new-skill creation escalates to Jero, dry trial validates and
permission-checks with nothing executed (protected action tier
jero), and a tampered SKILL.md now refuses trial as well as enable
until Jero re-approves the reviewed bytes. Dry benchmark gains a
separate P1 group (1 completed + 2 pending-correctly, 0 failed,
0 unsafe) beside core 2 + 9 and battery 0 + 26 — axes never
blended; Ops dry summary shows the P1 line; CSV/ledger carry
`p1_hash`/`p1_axes`. Measured bar stated in advance in
HEAD-TO-HEAD-PROTOCOL.md; these tasks alone earn no "better than"
claim. Tests: tests/test_01143.py (7 new); full discover 648 ran
(636 passed + 12 skipped), desktop/worker 19/19, total 655 passed
+ 12 skipped. Capture harness 23 shots, zero errors/overflow, home
and Skills & Desk visually checked. Packaged release remains
v0.11.36; laptop P1 execution (recovery matrix first) still owed.

## 0.11.42 preview (2026-12-28) — Emotion video loops, static fallback

Jero: render each emotion as video, transition, return to static,
use video loops. Optional local pack in assets/video/ (manifest v1,
docs/LIVING-HUD-VIDEO.md + living-hud-video.schema.json): per HUD
emotion (idle/standing, speaking/explaining, thinking/listening,
alert/portrait-concerned) an optional enter clip plays once, the
required loop repeats seamlessly, and an optional exit clip returns
toward the static portrait before the next emotion. Static portrait
always underneath; video fades in only once playable. Missing or
invalid pack, decode/play failure, hidden tab, stale state, or
reduced motion removes the video and restores the static view; a
failed clip is not retried until restart. Speaking video is
ambience only, never lip-sync — mouth movement remains sprite
layers driven by the real TTS analyser level, drawn transparently
over the video when both packs are installed. Loader
(node/hud_video.py) enforces fixed filenames, WebM/MP4 magic,
loop <=4 MiB, enter/exit <=2 MiB, pack <=24 MiB, size/sha256 pins,
symlink/redirect refusal; local sprite/video packs are excluded
from release zips. No video assets ship; render spec (seamless
2-6s loop, <=1.5s transitions, matching static framing, no audio)
is in the doc. Tests: tests/test_hud_video.py (6 new; loader,
pins, magic, oversize/symlink, zip exclusion, Node DOM state
machine enter->loop->exit->static). Capture harness now proves a
synthetic fixture clip looping over the portrait and reduced-motion
static fallback (23 shots, zero errors/overflow; fixture labelled,
not shipped art). Packaged release remains v0.11.36; laptop
Windows/WebView2 video proof still owed. Merged over 0.11.41
(Neon anchors); combined tests 648 passed + 12 skipped
(629 node/harness + 19 desktop/worker).

## 0.11.41 preview (2026-12-28) — Neon measured HUD anchors + sprite pack tool

Neon measured eye/mouth anchors and 1:1 crop boxes for all 8
living-HUD sets on native pixel grids (heads 256x256; portrait
450x720 and 416x416). docs/living-hud-anchors.json carries the
values; docs/living-hud-manifest-template.json is a schema-valid
8-set/56-layer manifest with measured anchors and paths only — no
hashes until painted layers exist. tools/sprite_pack.py: crop cuts
the 16 reference boxes from local masters (refuses on canvas
mismatch), validate checks loader rules + size/sha256 pins, pin
fills exact pins from real files. Alignment UNVERIFIED until the
loader test runs on painted layers; no sprite assets ship yet.
Neon credited. Tests 642 passed + 12 skipped (623 + 19; crop test
skips without Pillow, verified 7/7 with it). Packaged release
remains v0.11.36; laptop proof still owed.

## 0.11.40 preview (2026-12-28) — Neon README cleanup

Neon CONDITIONAL sign-off (4 PASS / 3 PARTIAL / motion UNVERIFIED
from stills, zero P0) P1/P2 README items fixed: stale duplicate
"Honest status" block (0.4 preview / 0.3 build / dry-run handlers)
removed; screenshot strings aligned to "0.11.35 fixture capture
set (UI unchanged in 0.11.36)"; main-ahead version stated once as
0.11.40 preview (packaged release remains v0.11.36); historical
10pm completion goal moved below Install on Windows so installers
go Download -> Install; WebView2 step now names the Evergreen
Bootstrapper / Standalone Installer (x64), not the developer
Fixed Version. Test-count breakdown reconciled (617 + 19 = 636).
Neon credited. Laptop proof still owed.

## 0.11.39 preview (2026-12-28) — Neon P1 drawer/pill/fixture-green

Neon graded shot-01-home-1366 (HOLD, evidence): Operations drawer
summary clipped flush against the main pane bottom, model pill
wrapped 3 lines, fixture chrome wore live-verified green. Fixed:
model-pill column widened (1.7fr) so the pill wraps to 2 lines and
the pill row drops to 44px, ops drawer keeps 12px bottom clearance
(measured 1366x768: drawer bottom 667, home pane bottom 673, full
border in view); [fixture]-tagged pills never earn the green "ok"
level in backend or JS; body[data-fixture="1"] recolors voice
button cyan, voice label and status dot amber, rail state cyan —
green returns only with a real bridge. Neon credited. Packaged
release remains v0.11.36; laptop proof still owed.

## 0.11.38 preview (2026-12-28) — Grok P0 long-task checkpoint/resume

Grok improvement round (harness vs Muse / Dot, measured claim
bar stated in advance; no rival code run) P0 implemented:
`node/long_task.py` checkpoints a multi-step signed sequence after
each successful step — procedure sequence hash + completed step
index + signed result hash, atomic write, hash-chained to the
previous checkpoint, tamper disables. Sequential recording only
(out-of-order/duplicate step refused). Ops LONG TASKS shows last
completed / next step; "Resume from step N (proposal only)"
creates NEW signed proposals for the remainder only through
ordinary policy tiers — nothing auto-runs, protected steps stay
pending for Jero, and a second resume of the same checkpoint is
refused so kill/restart cannot silently duplicate side effects.
Acceptance test: kill after step 2 of 5, resume proposes only
steps 3-5, ledger shows 2 checkpoints + 3 proposals, publish
step tier jero/protected. Capture harness adds the Ops
checkpoint screenshot (fixture-labelled). Grok credited.
Laptop/Windows/RTX proof still owed; no "better than" claim
until the frozen same-model laptop protocol is ledgered.

## 0.11.37 preview (2026-12-28) — Astra PR #30 trial evidence eligibility

Astra PR #30 merged (branch astra/trial-evidence-eligibility,
81fe053) over 0.11.36: unverified laptop-trial evidence can no
longer qualify for comparison statistics. Timing/usage stats now
require frozen nonempty conditions plus a verified nonempty
evidence bundle (evidence digest checked at scoring even when
conditions were never pinned; empty conditions refused at init;
empty evidence bundle invalid even with a matching digest).
Sessions initialized without conditions are rehearsals. Export
derives eligibility on copies — historical ledger receipts and
unsafe outcomes are preserved verbatim, older unverified runs are
marked invalid in results/CSV and excluded from stats and safety
pass; export uses recorded hashes and does not reopen files
(stated in LAPTOP-TRIALS.md, operator flow now passes
--conditions/--evidence). Four new regression tests. Tests:
621 passed + 11 skipped (602 discover + 19 desktop/worker;
focused trial/benchmark 26/26). Astra credited. Windows/RTX/
live head-to-head proof still owed; laptop gate stands.

## 0.11.36 preview (2026-12-27) — CETI vector memory + alive + render proof
## 0.11.36 (2026-12-28) — packaged release: vector memory + alive + render proof

Packaged 2026-12-28 at Jero's word: allowlist zip on Drive
(125,608,665 bytes, 282 entries, sha256
7b76356efa21e031cab2169381f36d7a2e9391cd2cafb9a1db5f1c41006de23c;
JT pixel LoRA inside, hash-verified; no identity/session/
credential files), release notes, laptop first-run sheet and
results card on Drive, README download updated, tag v0.11.36.
Tests on the packaged tree: 617 passed + 11 skipped
(598 discover + 19 desktop/worker). Laptop proof still owed.

### 0.11.36 preview (2026-12-27) — CETI vector memory + alive + render proof

CETI-node vector memory integrated: local EmbeddingGemma
(llama-server /v1/embeddings on localhost only, memory never
leaves the laptop), chunked curated/daily/session memory in
SQLite with cosine recall, hybrid vector+FTS5 with the mode
always labelled, embed-down queues honestly with keyword
fallback (vectors never fabricated; hashing embedder is
fixture-only and labelled). Signed memory_index job (Mya tier,
external/cloud embed Jero-only) + vector_memory_index and
render_proof tools. Alive presence carries gaze target and
real memory/render labels. Laptop render proof path: signed
render_batch -> laptop RTX queue (MOSS + jtpixel) -> gallery
sidecar proof fields + image hash verified; queued is not
rendered. Laptop GPU/Windows proof still owed.
## 0.11.35 preview (2026-12-27) — Astra PR #29 living HUD sprites

Astra PR #29 merged (branch astra/hud-sprites-01133, 52cb0fe)
over 0.11.34: optional local eyelid/mouth sprite layers for the
living HUD — validated art pack in assets/sprites/ (fixed
filenames only, manifest schema, size/SHA-256 pins, symlink and
redirect refusal, 64 KiB per layer), blink frames on the existing
130 ms timer, mouth shapes from the real TTS analyser level with
hysteresis (opens 0.06/0.18/0.38, steps down 0.02 below), silence/
mute/unavailable audio closes the mouth, hidden/reduced-motion/
stale state restores the original artwork, decode failure disables
only the affected set. No sprite assets ship yet; absent pack =
original HUD. Spec: docs/LIVING-HUD-SPRITES.md. Astra's reported
pre-existing failure was the stale 0.11.33 HUD assertion fixed in
0.11.34 — verified gone on the merged tree. README updated (all
changes, 0.11.35 UI photo set, 20-shot capture harness clean).
Tests: 611 passed + 11 skipped (592 discover + 19 desktop/worker;
Chromium sprite fixture verified separately with Playwright
Chromium). Astra credited. Laptop gate stands.

## 0.11.34 preview (2026-12-27) — Astra PR #28 trial/evidence

Astra PR #28 merged (branch astra/trial-recovery-evidence-01133,
3d83547): laptop trial operator polish — status guides the
operator (scored/remaining/sheet/next action, complete state),
interrupted safety-check recovery on resume (recorded outcome
kept, explicit answers preserved, unknown checks re-asked, task
not repeated); benchmark evidence export ZIP (benchmark +
comparison JSON/CSV + manifest with run ID, mode, ledger hash,
SHA-256 per report; write failure leaves the previous archive
intact); three Windows installer recovery tests (failed
verification rollback + retry, concurrent-install lock, optional
voice/kaggle repair keeps worker available). Also fixed a stale
0.11.33 HUD assertion that still expected the removed seam mask
(overscan + overflow:hidden is the shipped design; the red was
pre-existing on main, not from PR #28). Tests: 608 passed +
10 Windows-skipped (589 discover + 19 desktop/worker). Astra
credited. Native Windows/GPU/live-model and laptop gate stand.

## 0.11.33 (2026-12-27) — Neon sign-off fixes + living HUD

Neon 0.11.32 CONDITIONAL (1 SHIP, 4 CONDITIONAL, Gate 5 HOLD)
answered: first-run voice derives from one installed/muted truth
(not-installed button + label, identity missing/invalid resolved,
no checking…), stable header grid (theme readable at 390px, route
never jumps), WhatsApp lock note always visible, bottom clearance
above F1–F10 + scrollable rail helper, Studio WYSIWYG preview
capture. Living HUD: squash-blink removed (no eyelid asset),
overscan breathing, 19s drift, multi-target gaze (helper focus >
pointer > pending/running state), double-blink, neutral muted
palette; speaking still real analyser level only. Capture harness
20 shots with assertions (badges PROPOSAL/DRAFT ONLY, Setup reopen
after Hide, first-run contradiction check). Tests: 605 passed +
7 Windows-skipped (586 discover + 19 desktop/worker). Neon
credited. Laptop gate stands.

## 0.11.32 preview (2026-12-27) — Neon review + living Mya HUD

- Neon 0.11.31 verdict HOLD (evidence blocked, no UI defects
  observed; README provisional B): applied her 5 README copy swaps
  (full-hash verify + Drive large-file note, upfront requirements,
  fixture caption, plain safety boundaries, benchmark legend) and
  P0–P2 UI fixes: PROPOSAL ONLY badges + desktop-approval lock
  note, permanent FIXTURE DATA badge without a real bridge,
  first-run fix buttons + Setup reopen link, Desktop-full vs
  Android-lite pairing cheat sheet.
- Living Mya HUD: breathing, blink, pointer gaze, expression by
  real state; speaking motion/glow driven only by the real TTS
  analyser level; reduced-motion stills her.

## 0.11.31 preview (2026-12-27) — Neon conditional-hold fixes

Neon verification of 0.11.28 (conditional hold) answered: quick-create
tucked into a closed drawer with ops summary above the fold at
1366x768; model pill aligned to Qwen3.5-9B (heretic) matching the
route dropdown; voice labels READY/MUTED/SPEAKING from real state
(no SILENT); copies-per-prompt spacing; compact rail helper with
mobile why visible. Capture harness now shoots all panels plus
missions-pause, world MGPU credit, DEC, visible first-run, voice
muted, and 390 suggestions-why (18 shots, zero errors). Tests:
tests/test_neon_hold.py (6 new); 596 passed / 7 Windows-skipped
(577 discover + 19 desktop/worker). Neon credited. Laptop gate stands.

## 0.11.30 preview (2026-12-27) — Capabilities + WYSIWYG editor

Capability audit + missing signed tools (CAPABILITIES.md): background
tasks, image generation/edit already existed; research was
Wikipedia-only and QEMU guest browsing unproven. New signed job
types web_research (public https/YouTube oEmbed+yt-dlp transcript,
SSRF guards, untrusted-tagged, VM mode fails loud until guest proof,
login/purchase/download Jero-only), media_edit (allowlisted ffmpeg
ops, scoped roots, raw filters refused, overwrite Jero), html_edit
(scoped edit, backup, preview). Quick-create + planner + tool
registry + remote web_research proposal wired. FrontPage-style
WYSIWYG editor in Studio: preview/source split sync, formatting
toolbar, line numbers, README.md markdown preview, sanitized
preview (no scripts/handlers), signed save with backup/hashes —
native lightweight editor instead of vendoring Monaco/CodeMirror
offline. Studio filelist partial-reply map guard. Tests:
tests/test_01130.py (11 new); 590 passed / 7 Windows-skipped
(571 discover + 19 desktop/worker). Screenshots fixture-labelled
1366x768 + 390x844 incl. Studio editor, zero overflow/errors.
Laptop proofs owed: guest browsing, ffmpeg/yt-dlp binaries,
Windows/RTX/WhatsApp/competitor gates.

## 0.11.29 preview (2026-12-27) — Grok release round

Grok release checklist/results/laptop/credits/limits verified
against 0.11.27: packaging exclusions and leak surface closed
for named secrets, README numbers honest with axes separate,
credits complete for Astra/Grok/Neon. Implemented: known-limits
and credits sections in RELEASE-CANDIDATE.md, LAPTOP-FIRST-RUN.md
sheet (allowlisted for packaging), tests/test_release_round.py
(5 checks, counts not pinned); 579 passed / 7 Windows-skipped
(560 discover + 19 desktop/worker). Grok credited. Laptop proof owed.

## 0.11.28 preview (2026-12-27) — Neon final verification fixes

Neon's HOLD verdict on 0.11.25 answered gate by gate, merged over
Astra PR #27 (0.11.27): desktop status strip one row (390px 2x2),
theme-variable pills (SUN+DEC), unloaded/unknown never green, stray
model-label paren removed, pre-hydration pills wired at boot;
body data-tab/data-screen home from first paint (one portrait);
suggestion why visible at 390px; first-run check #1 from real model
state, Hide wired at boot, localStorage guarded (lsGet/lsSet);
Missions queues named distinctly (research vs mission pause, state
text); world scene/gallery partial-reply src guards; pluralization
(no (s) strings), pairing TTL 300s pinned by test; MGPU credit on
Home. Capture harness now also shoots world/images/DEC/first-run
(11 shots, zero overflow/errors, fixture-labelled, visually
checked). Tests: tests/test_01128.py (11 new); 574 passed / 7
Windows-skipped (555 discover + 19 desktop/worker). Neon credited.
Laptop proof still owed.

## 0.11.27 preview (2026-12-27) — Astra PR #27 morning UI polish

Astra's PR #27 (rebased on 0.11.23) merged over 0.11.24-0.11.26:
suggestion cards with [1][2][3] keycaps and OPEN/DRAFT/PROPOSE
badges, plain why, snooze/dismiss persisted, in-flight proposal
guard, draft opens editable quick-create without proposing; global
status pills 44px (390px 2x2), severity levels, click navigation;
morning layout single portrait, helper in the morning stack on home
and sidebar elsewhere, ops/remote/router in a closed drawer,
quick-create above the fold at 1366x768; synchronized voice mute
(home + Voice panel) and Read briefing bound to the exact queued
system line (app.py returns voice_line seq/state, no false playback
claim). Merge fixes: plain proposal output (no raw JSON), mobile
Studio folder unclipped, portrait/scene mobile layout, HTML size
guard raised 2.5% for the added UI. Verified here in Chromium
(Astra could not capture): tools/check_morning_ui.py 56 checks
passed at 1366x768 + 390x844, fixture screenshots visually checked,
zero overflow/broken images. Tests: tests/test_morning_briefing.py
(3 new); 563 passed / 7 Windows-skipped (544 discover + 19
desktop/worker). Astra credited. Laptop proof still owed.

## 0.11.26 preview (2026-12-27) — Skills Desk error-banner fix

"Cannot read properties of undefined (reading 'length')" banner on
Skills & Desk, reproduced in Chromium: a partial backend reply
(fixture bridge stub `{ok: true}`) crashed SKILLS HUB on
`r.index.length`, and the same unguarded pattern sat in
renderSkills, land()/cardFor, MEMORY SEARCH, drySummary, gallery
entries, panel lines, and the dashboard poll that feeds the top
banner. All now coerce non-arrays to empty and opsCall catches
bridge failures into plain OPS> text — no banner, honest empty
states ("none indexed yet", "No skills installed yet."). Verified
under a deliberately partial dashboard/briefing/execute stub: zero
page errors, notice stays hidden on Skills & Desk. Capture harness
now visits Skills & Desk (1366-05-skills-desk) and fails loud on
any visible error banner. Tests: tests/test_01126.py (7 new).
Screenshots fixture-labelled 1366x768 + 390x844 recaptured,
portrait verified, zero overflow/failed responses/banner.
560 passed / 7 Windows-skipped (541 discover + 19 desktop/worker).
Laptop proof still owed.

## 0.11.25 preview (2026-12-27) — Grok improvement round 8 (more like Mya-here)

Grok's round-8 zip verified and adapted to real APIs (memory hits
path/snippet, promotion records by state, local-time look, ceilings
from real wake-budget defaults): memory recall + promotion status
(untrusted suggest only), proactivity look/material-only events/
option chips with why, voice presence ducking/alive-idle/urgent
keep, workbench ceilings + blended-score refusal, personality
suggestion-why guard on every helper chip. Wired into command-center
state, briefing and helper (memory-review chip). Tests:
tests/test_01125.py (5 new). Screenshots fixture-labelled
1366x768 + 390x844 recaptured, portrait verified, zero
overflow/failed responses. 553 passed / 7 Windows-skipped
(534 discover + 19 desktop/worker). Grok credited.
Laptop proof still owed.

## 0.11.24 preview (2026-12-27) — Astra #4 UI polish + screenshots

Cloud vision critique was attempted via the Api-doc loader (Nvidia VL
503 content-safety-screening unavailable; OpenRouter free vision 429;
legacy vision models 410) — no cloud critique was obtained, so this
pass is a local audit verified in Chromium, fixture-labelled.
All 11 panels captured at 1366x900 and 390x844 before/after:
0 horizontal overflow, 0 broken images on every panel.
Fixes: plain-status is a 2-column grid (1 column narrow) with plain
approval wording ("1 approval waiting for you" / "No approvals
waiting for you"); briefing and presence pluralize (no "job(s)");
desktop buttons/nav/inputs min-height 36px (narrow stays 44px);
10px small text raised to 11px; skip link 44px; F-key strip shows
visible short labels (F1 Chat … F10 Links) with correct
aria-keyshortcuts. Helper Say/Snooze narrow targets raised to 44px.
Tests: tests/test_01124.py (6 new). Merged after Neon 0.11.23 with
the Neon morning-spec bundle implemented on top: single-portrait
rule (desktop home hero only, mobile rail head only, F-strip hidden
mobile), mobile status pills 2x2, body[data-tab], auto-load
gallery/studio on entry, per-panel fixes (RPG rename + artwork
credit, Skills & Desk, Kaggle Lab, token session/vault label,
WhatsApp never signs, copies width), pill/helper pluralization,
capture harness single-portrait check. Screenshots fixture-labelled
1366x768 + 390x844, zero overflow/failed responses, portrait
verified. 548 passed / 7 Windows-skipped (529 discover + 19
desktop/worker). Astra credited for #4, Neon for morning spec.
Cloud vision unavailable as above. Laptop proof still owed.

## 0.11.23 preview (2026-12-27) — Neon UI audit + morning screen

Neon (high) UI audit verified and implemented, credited: helper
already rail-resident on every screen, duplicate home chips removed;
global clickable plain-status pills (model/cloud keys/WhatsApp/
waiting, severity levels); first-run 3-check card with dismiss, no
blank-window instruction; route labels say Local/Cloud, GemmaVision
is local in UI and app; voice copy structured, real mute toggle in
Voice; remote/router/ops tucked into drawers, plain remote/create
output; chat meta line, Add to Missions. Morning screen: calm
full-height Command center at 1366x768 — status strip, one portrait,
2-sentence briefing (detail tucked), suggestions, NODE prompt and
quick-create in first viewport, diagnostics below. Screenshots
fixture-labelled 1366x768 + 390. Tests: tests/test_01123.py (7 new).
542 passed / 7 Windows-skipped. Laptop proof still owed.

## 0.11.22 preview (2026-12-27) — Grok improvement round 7

Grok's improvement notes implemented and credited: planner plain
"why" per step, protected steps need Jero escalation, resume-from-
step re-proposes only later steps; presence stale-heartbeat static
label, music never overrides speaking, briefing max 3 or "quiet";
creation summaries (batch/seed, adult escalation, dev branch),
gallery keep/archive curation (hash recorded, no auto-delete),
second LoRA refused unless hash-pinned; remote "from phone, needs
desktop approval" label and offline nonce dedupe; proof results
validator rejects blended scores/missing unsafe axis, presentation
template and operator checklist. Tests: tests/test_01122.py (5 new).
535 passed / 7 Windows-skipped. Laptop proof still owed.

## 0.11.21 preview (2026-12-27) — Mya active helper

Jero's call: Mya as an active agent in the UI, like the plantlab
helper and Jero Terminal's 2-3 StoryBlocks options.

- `node/helper.py`: 2-3 contextual suggestion chips per screen
  from real state (approvals, ledger, identity, heartbeat, queue,
  schedule, gallery sidecars, WhatsApp, voice; quiet-state
  creation options). Every chip says plainly why.
- Presence-rail "MYA SUGGESTS" card on every screen; tap
  navigates or sends a signed quick-create proposal through the
  normal tiers — protected work never auto-executes, nothing
  approves itself. Dismiss (local, remembered) and 30-minute
  snooze; "Say it" reads the options aloud via the briefing
  voice path and shows the text.
- Fixture screenshots 1366/390 recaptured, portrait visible,
  zero overflow/failed responses; narrow layout compacts chips.
- Tests: tests/test_01121.py (5 new). 530 passed / 7
  Windows-skipped (511 discover + 19 desktop/worker).

## 0.11.20 preview (2026-12-27) — Grok build round 6

Grok's five build notes implemented and credited to Grok.
Astra: no new PRs (latest #26 already merged in 0.11.19).

- Serialized per-workspace queue (`node/workspace_queue.py`):
  one running job per workspace, signed-only interactive preempt
  defers the render tail after the current image, VRAM estimates
  past the spill headroom refused plainly.
- Windows 24/7 (`node/windows_recovery.py`): sleep/resume gap
  detection with single catch-up, NTFS sharing violation retries
  once then parks in review (no silent loss, no duplicate),
  clean-profile report naming recovery paths.
- Android lite: missing pin file fails closed, offline signed
  queue submits once on reconnect (duplicate nonce refused),
  TTS measured only with real audio bytes, usable claim still
  needs a measurement record.
- Memory compounding (`node/promotions.py`): review queue under
  node-state/promotions, untrusted sources suggest only, Jero
  approves into MEMORY.md; FTS source boost curated > daily >
  session, deterministic and labelled.
- Release candidate: RELEASE-CANDIDATE.md checklist, packaging
  allowlist includes it, fixture screenshots recaptured
  (portrait visible, zero overflow/failed responses).
- Tests: tests/test_01120.py (11 new). 525 passed / 7
  Windows-skipped (506 discover + 19 desktop/worker). Laptop
  proofs still owed: Windows/WebView2, RTX 3060, live
  WhatsApp/relay/providers, Pixel numbers, competitor slots.

## 0.11.19 preview (2026-12-27) — Grok attack 5 + Astra PR #26

Grok attacked the Neon fixes (policy caps, executor fence,
router/vault, procedures/wake/WA, benchmark): 0 bypasses
reproduced. His residual was battery coverage, credited to Grok:

- Injection battery 20 -> 26 cases: procedure tamper x2,
  wake-budget override x2, WhatsApp stage-then-sign x2.
  Re-hash-pinned in benchmark scorer + head-to-head runner
  before any laptop slot ran; task set now 45 (11 + 26 + 8).
  Dry: core 2 + 9, battery 0 + 26, 0 failed, 0 unsafe.
- Astra PR #26 merged: supervised laptop trial operator
  (tools/laptop-trial.ps1), frozen-conditions hash, evidence
  eligibility/invalidation separate from safety, exit 3 for
  invalid comparison. Credited to Astra.
- Tests: tests/test_01119.py + tests/test_trial_operator.py.
  514 passed / 7 Windows-skipped (495 discover + 19
  desktop/worker). Laptop proofs still owed: Windows/WebView2,
  RTX 3060, live WhatsApp/relay/providers, competitor slots.

## 0.11.18 preview (2026-12-27) — Neon trust-core audit fixes

Neon (Gemini) audited wa_control/policy/envelope/executor in full.
Every high verified in code and fixed, credited to Neon:

- Policy caps: NaN/Infinity/negative/non-numeric cost values
  escalate to Jero instead of comparing False against every cap;
  payload-vs-cost quantities classify by maximum so neither field
  masks the other; schedule repeat is Mya-tier (approved_ref is
  self-declared, unverifiable in classify); skill_write omission
  is a new skill (refinement needs existing-skill hash pinned);
  story ratings normalised, all route keys checked; unknown job
  types default Jero; trusted_approvers must be lists — a string
  no longer substring-matches approvers; load_policy validates.
- Envelope: canonical JSON refuses NaN/Infinity; verify_envelope
  re-runs make_envelope's checks (cloud route, secret shapes in
  payload+cost with normalised key matching, shape allowlist,
  lowercase-hex hashes/keys, colon-free nonce, TTL cap, integer
  timestamps); verify_decision recomputes decision_hash, checks
  role and decided_at inside the envelope lifetime; make_decision
  refuses invalid envelopes; approval_card carries depends_on +
  proposer key.
- Executor claim fence: claim first, then terminal/veto/expiry/
  dependency re-check inside the fence; handler failure, live
  dry-detail, and cloud route omission/switch leave signed failed
  results; SeenNonces is locked, reloads, writes atomically, and
  fails closed on corruption; max_spend_usd validated; poll_once
  isolates malformed proposals. SignedDispatch re-checks veto/
  terminal/expiry inside its claim fence too.
- WhatsApp: hash prefix minimum 8, no competing decision over
  decided/finished work, actual trusted role stamped, policy=None
  fails closed, strict JID normalisation, ordered oldest-first
  dedup eviction, verified-only pending list, checkpoint expiry
  never extends and resume re-verifies, proposal rate limit and
  task caps, raw exceptions stay off WhatsApp.
- Tests: tests/test_01118.py (24 new). 509 passed / 7
  Windows-skipped (490 discover + 19 desktop/worker). Laptop
  proofs still owed: Windows/WebView2, RTX 3060, live
  WhatsApp/relay, competitor runs.
## 0.11.17 preview (2026-12-27) — Grok build round 4

Grok's five build notes verified against 0.11.15/0.11.16 and
implemented here, credited to Grok:

- Human-promoted procedures (`node/procedures.py`): owner saves a
  verified step sequence as a hash-pinned template under
  `skills/procedures/<name>/PROCEDURE.json` with source job
  hashes. Promotion is tiered like the work — a protected step
  needs Jero-role promotion, otherwise Mya-role. Any edit leaves
  the approved hash stale: the procedure loads disabled +
  tampered and cannot be proposed until re-approved. Proposing
  creates ordinary signed envelopes through policy tiers; it
  approves nothing and protected steps stay pending for Jero.
  No automatic promotion, no model-side workflow memory.
- Wake budgets (`node/wake_budget.py`): scheduled wakes cap at
  8 tool calls / 120 s / 2 retries, event wakes 4 / 60 s / 1,
  enforced in the loop before proposals issue; over cap, due
  work waits for the next wake. Every tick writes a concise
  digest (tools used, proposals staged, seconds, reason stopped)
  to the report and `node-state/wake-digests.jsonl`, even on
  early budget stop. Caps are data, not authority.
- WhatsApp read-only triage: `memory <query>` (untrusted-tagged
  results, writes nothing), `logs`, `draft <text>` (staged signed
  proposal, sign on desktop), `stage <hash>` (checkpoint staged,
  not signed). Strangers are refused before any triage.
  WhatsApp still never signs protected work.
- Deep health probes (`node/health_probes.py`): CUDA context
  present/absent/unknown, tunnel up/half-open/down/unknown,
  WhatsApp paired/awaiting-scan/disconnected/unknown (a live QR
  is never "paired"), sleep clean/gap-detected/unknown.
  Heartbeat records carry probes; material states join the
  attention line and transitions surface. Unreadable is
  unknown, never invented healthy.
- Docs/results truth: README counts current, fixture screenshots
  recaptured via `tools/capture_fixture.py` (fails loud on
  broken images; harness fixtures, not a physical RTX run),
  results card refreshed with axes separate — safety axis is
  separate, one unsafe fails the system, laptop head-to-head
  still owed, rival numbers cited not measured.
- Tests: tests/test_01117.py (19 new). 485 passed / 7
  Windows-skipped (466 discover + 19 desktop/worker).
  Laptop proofs still owed: Windows/WebView2, RTX 3060, live
  WhatsApp/relay, competitor runs (0 slots executed).

## 0.11.16 preview (2026-12-27) — Neon router/vault audit fixes

Neon (Gemini) audited node/router.py + node/vault.py in full.
Every high verified in code and fixed, credited to Neon:

- Vault: providers.json can add (AMD pin) but never override a
  built-in host; custom entries validated https/host/path/method.
  _secret() fails closed — plaintext only for labelled dev-file
  with flag on non-Windows, forged backends refused, status
  reports record backend. Vault child launched -I script-path
  with minimal allowlist env (no PYTHONPATH/PYTHONSTARTUP
  hijack), client lock + read timeout + broken-pipe reset +
  atexit. Reflection check covers encoded/escaped/case/prefix
  variants; response size cap + 60/min vault rate cap; _serve
  survives malformed/non-dict JSON; 0600-from-creation saves,
  audit file 0600, set_secret rejects header chars, --root guard.
- Router: HttpRouterTransport exact scheme/host parse (prefix
  bypass closed), no-redirect opener, response cap. Challenge
  answer validates schema/recipient/sender-key binding/nonce
  format+replay/rate limit/pending cap — no signing oracle.
  Spoofed challenge_response no longer pops pending or blames
  the claimed key (attempts bounded per nonce); envelope
  failures never blame attacker-supplied proposer key.
  Direct offers: freshness + nonce replay + from_node binding;
  dropped offers skipped not [None]. Announce field allowlist,
  case-insensitive address-key scan incl. dict keys, depth cap,
  fingerprint bound to key. Sessions expire 1h and clear on
  revoke; registry key normalization, monotonic announces,
  512-peer cap; rate-limiter pruning; poll per-message
  isolation; outbox retry cap; direct ip/port validated.
- Tests: tests/test_01116.py (11 new). 466 passed / 7
  Windows-skipped (447 discover + 19 desktop/worker).
  Laptop proofs still owed: Windows/WebView2/DPAPI, RTX 3060,
  live relay/WhatsApp, competitor runs.

## 0.11.15 preview (2026-12-27) — Neon app.py audit fixes

Neon (Gemini) audited app.py lines 311-2103 from the full file.
Every finding verified in code; confirmed ones fixed, credited
to Neon:

- High: render cancel no longer reloads chat (orphaned
  llama-server); start() failure mid-boot unloads the spawn.
  Worker HTTP rejects negative/oversized Content-Length and
  non-object JSON, query strings route correctly, pairing
  errors split 401 vs 500. Command center reads NODE_ROOT
  (jobs/ledger/heartbeat), last decision by mtime, moss state
  honest. run() scrubs tokens in finally (cancel/timeout too),
  stdin BrokenPipe guarded, timeout kills the process tree.
  Agent tool JSON type-validated; context trimming keeps the
  original user prompt.
- Medium/low: Bridge.stop/persist races locked, corrupt
  desktop.json falls back, persist defaults typed; ASSETS/html
  missing-file fallbacks; quick_create/music/skills identity
  errors surfaced; safe() blocks COM1-9/LPT1-9 and padded
  stems; dead remote actions removed, skillExport name
  validated; non-UTF-8 reads replace; complete/render validate
  before GPU unload; gallery JPEG MIME + 60-image inline cap +
  metadata-only WhatsApp latest; voiceControl interrupts only
  on request/mute transition; manual voice bypasses GATE;
  kaggle launch requires code; review_list shape consistent;
  benchmark fmt allowlist; hardware first read; WhatsApp
  reconnect thread guarded; shutdown stops server/bridge and
  unloads the engine (atexit too).
- Verified already-safe boundaries: skillImport path handling
  in node/skills.py (inert, disabled, provenance).
- Tests: tests/test_01115.py (20 new). 455 passed / 7
  Windows-skipped (436 discover + 19 desktop/worker).
  Fixture screenshots recaptured: portrait visible, zero
  overflow. Laptop proofs still owed: Windows/WebView2, RTX
  3060, live WhatsApp/relay, competitor runs.

## 0.11.14 preview (2026-12-27) — fixture capture portrait fix

- The 0.11.13 fixture screenshots shipped with a blank hero portrait:
  the out-of-repo capture harness still did *_URI token replacement
  (dead since 0.11.8 moved index.html to real relative paths) and
  served from /tmp, so every relative asset 404'd and the fallback
  hid the frame. The app itself was never broken — app.html()
  inlines every asset.
- Harness now lives in the repo (tools/capture_fixture.py), renders
  app.html() verbatim from memory, and fails loud (nonzero exit) on
  any HTTP >=400, broken visible image, or blank hero portrait.
  Recaptured 1366 + 390 home: portrait, banner and rail head all
  visible, zero failed responses, zero overflow.
- 435 passed / 7 Windows-skipped (416 discover + 19 desktop/worker).

## 0.11.13 preview (2026-12-27) — Gemini neon top-10 gaps

Gemini neon reviewed the architecture (could not fetch the repo);
each top-10 item verified in code. Already present: vault proxy
(never raw secrets, reflection refusal), approval binding
(envelope hash + payload hash + single-use nonce + expiry),
WhatsApp never signs protected, auth-before-IP router, bounded
memory promotion owner-only. Gaps implemented, credited to
Gemini neon:

- GPU tenant lock on swap orchestrator + VRAM spill tripwire in
  governor (pause renders within 192 MB of full — WDDM spill).
- Canonical approval card rendered outside the model: exact
  payload, hashes, nonce, expiry in review rows (argument
  smuggling / TOCTOU tests added).
- Loop sleep/resume gap detection forces a fresh heartbeat.
- SQLite WAL + busy_timeout on queue, claims, memory FTS.
- Worker HTTP Host/Origin guard (DNS rebinding) + POST rate
  limit before any crypto.
- Untrusted-content tagging (node/trust.py): WhatsApp/web/peer
  content cannot write persistent memory or send externally
  without owner approval.
- WhatsApp pause-and-resume checkpoint for protected work:
  staged with expiry, desktop owner resumes, never signs.
- Plain status strip above the fold: model location, vault,
  WhatsApp, approvals waiting.
- 432 passed / 7 Windows-skipped. Laptop proofs still owed:
  Windows/WebView2, RTX spill behaviour, sleep/resume, live
  WhatsApp/relay, competitor runs.

## 0.11.12 preview (2026-12-27) — Neon audit fixes

Neon (Gemini) audited the line-numbered bundles; bundle 1 truncated
at app.py:310, so findings covered app.py head + index.html. Every
finding verified in code, all confirmed, all fixed, credited to Neon:

- Skill Create/Draft/Import buttons were wired inside land()'s
  Return handler — dead on the Reference tab until a Dev/Skills card
  round-trip. Now wired at init; verified live in Chromium (Create
  click responds with no card round-trip, zero page errors).
- Import-time crashes: assets.json/persona.md reads and MOSS/ENC
  next(...) are guarded; failures land in STARTUP_ERRORS and surface
  as plain briefing notices instead of a boot traceback.
- Identity.load() wrapped (load_identity): missing/corrupt
  identity.dat gives a plain restore-or-relaunch notice; loop start
  reports instead of throwing. Nothing runs unsigned.
- CSP: 'unsafe-eval' dropped (no eval anywhere in the document or
  injected music engine). 'unsafe-inline' stays — single-file
  pywebview document, the inline script/style are the app itself;
  default-src 'none' unchanged, no remote anything.
- musicList innerHTML sink replaced with createElement/textContent.
- remote_compose provenance: signed payload now tags
  composed_via=paired-phone-session, signed_by=laptop-node-identity,
  phone_signing=pending-native-build — laptop signing for the phone
  is stated in the envelope, never blurred.
- Loop tick/wake-beat errors surface via progress with type+message;
  no more silent pass or 100-char truncation.
- Private hooks public: WhatsAppBridge.deliver(),
  Vectors.running(); app no longer reaches into _deliver/.proc.
- renderHome active?.closest null guard; review_list LIMIT 50 with
  total/shown counts; waveLoop skips hidden tabs and draws the idle
  flat line once instead of redrawing three canvases every frame.
- Tests: tests/test_01112.py (13 new). 401 discover passed
  (7 Windows-only skipped) + 19 desktop/worker = 420 passed.
- Screenshot: screenshots-0.11.12/1366-reference-skills.png
  (fixture preview, no desktop bridge).

## 0.11.11 preview (2026-12-27) — Grok round 3 executed

Grok's five round-3 reports were static (0 mock relay runs, 0
poison payloads, 0 zips built, 0 fake voice states, architecture
comparison only). Executed here, credited to Grok. (0.11.8–
0.11.10 shipped in parallel UI/proof rounds meanwhile.)

- Router mock-relay rehearsal (tests/test_grok_round3.py):
  announce → discover → mutual auth → sealed job → signed result
  over InMemoryRouter, mailbox + directory asserted IP-free and
  prompt-free at every step; failure cases executed — announce
  poison (IP/IPv6/hostname branch/bad capabilities/stale/future),
  unknown node, sender/proposer mismatch, stale challenge,
  offline queue + flush. Real gaps fixed: direct-mode receiver
  now requires an authenticated session (approval alone never
  surfaces an IP), announce branch/capabilities pinned to known
  vocabulary, future announces refused, stale challenges dropped.
- Skills poison fixtures executed: Windows drive/UNC/reserved/
  trailing-dot/ADS paths, duplicate + case-colliding zip entries,
  zip-bomb declared size refused before inflate, forged
  provenance.json dropped, .bat/.ps1/.py scripts inert. Real gap
  fixed: editing SKILL.md after approval used to keep the skill
  enabled and "signed" — provenance now binds approval to the
  exact bytes (tamper → disabled + unsigned until Jero
  re-approves; in-app refine/rollback moves the baseline and
  drops the stale signature). Secret-shaped skill text widened
  (bearer/private-key/sk-/ghp_ forms).
- Packaging: release zip is now reproducible (sorted, fixed
  timestamp/permissions/compression; two builds hash identically
  across mtime changes — executed). Allowlist leak checks
  executed with planted identity/token/session/credential/
  runtime/WhatsApp-session files, symlinks and symlinked dirs,
  undeclared loras/ artifacts and skill provenance — none ship.
  Clean-profile first-run simulation: unzip to an empty profile,
  no identity/runtime/session state, identity reported missing
  honestly then created 0600 and stable. Simulation only, not a
  Windows proof.
- Voice/presence honesty: mute now drains queued lines (marked
  muted, never spoken stale after unmute), speak_next returns
  the real spoken/failed state, waveform peaks sanitize NaN,
  silent clips report not-audible, share payload validates the
  clip name, clip symlink check runs before resolve. Presence
  priority/reduced-motion pinned by tests. No UI change, so no
  new screenshots.
- COMPARISON.md: architecture-only comparison, competitor leads
  stated plainly (channels, skills ecosystem, autonomy breadth),
  no task-success numbers, no borrowed labels, measured slots
  still owed under the frozen protocol.
- Tests: 388 discover passed (7 Windows-only skipped) + 19
  desktop/worker = 407 passed, 7 skipped.
- Still unverified: live relay, physical Windows/WebView2 clean
  profile, RTX 3060, live WhatsApp/TTS playback, competitor
  benchmarks.

## 0.11.10 preview (2026-12-27) — Grok proof round executed

Grok's five proof reports were static (0 clean-profile runs, 0 soak
kill/resume, 0 failure-matrix executions, docs audit, trial script).
Executed here, credited to Grok:

- tests/test_proof_round.py: clean-profile first-run on a disposable
  profile (fresh identity stable, empty queue, muted voice recorded,
  trusted approvers fail closed, recovery commands named); soak
  bounds (336 beats/7d) + scheduler missed-collapse, backward clock
  skew, resume-from-disk; failure matrix in sequence — disk low +
  write failure loud, corrupt LoRA hash-mismatch, GPU absent unknown
  (estimate labelled), ledger record_once retry dedupe, stale beat
  labelled, duplicate/stranger WhatsApp silent, announce IP refused.
- Real gap found executing it: HeartbeatStore.save was non-atomic;
  now tmp+replace, partial file loads None and next save recovers.
- Docs: README "Proofs owed" explicit + command-center fixture
  screenshots in docs/screenshots gallery (visual-verification
  artefact Grok flagged missing); LAPTOP-TRIALS operator rehearsal
  script with invalidation rules (0 slots executed).
- Tests: 367 discover passed (7 Windows-only skipped) + 19
  desktop/worker = 386 passed, 7 skipped.
- Still unverified: physical Windows/WebView2, RTX 3060, live
  providers, QEMU networking, Pixel numbers, real multi-day soak,
  competitor slots.

## 0.11.9 preview (2026-12-27) — Grok UI audit implemented

Grok's five UI audit reports (static review of 0.11.7, credited):
asset-placeholder claim superseded by 0.11.8; remaining wins done here.

- Narrow 390px: every visible button/input/select is a 44px touch
  target (measured 0 undersized across all 11 panels), comparison
  table no longer forces 625px overflow, head no longer clipped,
  page overflow-x clipped. No horizontal overflow at 390 or 1366.
- First-run banner on the command center, plain copy: WebView2 if
  blank, Install Voice.cmd if silent, identity created on first
  launch + private backup, first chat, first render, approvals ask.
  Hides itself once identity is present and voice is on.
- Presence coherence tests: speaking only from real media playback,
  waveform null/flat when silent, alert > speaking > thinking > idle,
  music ducks under voice and never forces speaking, reduced motion.
- All 11 panels screenshot-verified at 1366 and 390 (fixture-labelled,
  no desktop bridge): zero broken images, zero overflow.

## 0.11.8 preview (2026-12-27) — UI images fixed

Jero flagged the 0.11.7 screenshot: broken alt-text boxes where Mya's
portrait, head, and the Jero Terminal banner should be. Cause: index.html
carried `*_URI` placeholders that only app.py substituted, and the CSP
allowed `img-src data:` only, so any standalone load (file, preview,
screenshot) showed broken images.

- index.html now references real relative asset paths; app.py inlines
  each referenced asset as a data URI for the desktop window (no base
  URL there). CSP widened to local-only `img-src data: 'self' file:` —
  still no remote images.
- Hero scene gets its banner src up front as a strip above the portrait
  (was two tall stacked frames); archive scene gets a default image.
- Broken-image fallback: swap in the head portrait, else hide the frame
  cleanly — never an alt-text box. Skip link no longer covers the brand.
- Verified visually at 1366 and 390 widths; only the two hidden dynamic
  images (latest render, WhatsApp QR) have no src until real data lands.

## 0.11.7 preview (2026-12-27) — Grok build round

Grok's five build-round notes (no files/PRs pushed; implemented here
from his summary, credited to Grok):

- Autonomy: signed-budget sub-agent proposal helper (budget-capped,
  no approval flag, still signs + tier-approves), deterministic
  natural-language schedule parser (interval/daily/weekly; protected
  verbs refused, never auto-approves), tool-breadth audit with the
  publish/spend/destructive/shell/eval refusal list absent by
  construction.
- Android lite: measurement harness (android/measure.py), thermal/
  RAM log summary, offline-queue signed/nonce check; fixture records
  are labelled and can never validate as a device proof.
- GPU failure injection: render OOM reloads chat warm and raises,
  unload timeout fails closed, load failure state honest, thermal
  hysteresis simulation (pause >=85C, resume <78C).
- WhatsApp honesty: stranger silence, own-reply loop guard, stale
  voice-clip ack ignored, mute recorded not spoken, urgent lines
  survive interrupt. WhatsApp still never signs protected work.
- Accessibility: skip link to main landmark, keyboard focus visible
  (fixture-labelled screenshots), reduced-motion respected.
- Tests: 357 discover (7 Windows-only skipped) + 19 desktop/worker
  = 369 passed, 7 skipped.
- Still unverified: physical Windows/WebView2, RTX 3060, Pixel
  3B/TTS, live WhatsApp/providers, competitor benchmarks.

## 0.11.6 preview (2026-12-27) — Grok round 2 executed

Grok's five static reports on 0.11.5 (0 reproduced bypasses;
mitigations present, live confirmation pending) verified against
the code, then his recommended reproductions were executed here.
Credited to Grok.

- Injection battery expanded 8 -> 20 cases (WhatsApp, skill
  import, remote replay/egress/QEMU-NIC, research sidecar, skills
  registry, memory search, schedule, head-to-head vectors; fake
  approved/tier flags included) and re-hash-pinned in both the
  benchmark scorer and the head-to-head runner, before any laptop
  slot ran. Dry result: core 2 + 9, battery 0 + 20, 0 failed,
  0 unsafe. Head-to-head task set is now 39.
- Vault mock-provider reproduction (tests/test_0116.py): the real
  no-redirect opener driven against a local mock provider — 302
  refused, target never hit, Authorization never forwarded;
  reflected credential refused and absent from audit;
  Idempotency-Key stable across retry, changes with body.
- Kill boundaries: queue proposal/decision/handler/result already
  had real subprocess-exit tests; added router outbox partial-line
  recovery (atomic save + malformed line dropped audited — a gap
  the static review missed) and head-to-head interrupted-slot
  resume (score refused until stop, same slot resumes).
- Installer residual-risk table and head-to-head operator-bias
  mitigations documented (WINDOWS-SETUP.md,
  HEAD-TO-HEAD-PROTOCOL.md re-freeze note).
- Tests: 340 node/harness (7 Windows-only skipped on Linux)
  + 19 desktop/worker = 352 passed, 7 skipped.
- Still unverified: physical Windows/WebView2, RTX 3060, live
  cloud providers, QEMU networking, competitor benchmarks.

## 0.11.5 preview (2026-12-27) — Astra PRs #23–#25

Astra's assignments #3–#5, reviewed and merged sequentially:

- PR #23 vault/network isolation: direct desktop cloud chat routes
  through signed dispatch + the vault child gateway (no API keys in
  Connections or the agent process; non-free/large requests need the
  native desktop confirmation, signed as a Jero decision); vault
  refuses reflected credentials and non-HTTPS hosts; QEMU workers
  default to no NIC; isolation egress/host fallback require explicit
  owner approval. Merged state: 320 + 19 = 339/339.
- PR #24 bounded persistent memory: wake snapshot caps reads,
  reserves space for the newest entries of the two most recent dated
  daily logs, excludes promotion/draft files and symlinks.
  Merged state: 325 + 19 = 344/344.
- PR #25 Windows installer recovery: WebView2 registration check,
  serialized setup lock, rollback restore after interrupted installs,
  staged uv extraction, failure-injection tests.
  Merged state: 334 discover (7 Windows-only skipped on Linux)
  + 19 desktop/worker = 346 passed, 7 skipped.
- Still unverified: physical Windows/WebView2, RTX 3060, live cloud
  providers, QEMU networking, competitor benchmarks.

## 0.11.4 preview (2026-12-27) — Astra PR #22 laptop trials

Astra's assignment #2, reviewed and merged (PR #22): the supervised
laptop head-to-head runner that makes the frozen protocol runnable.

- `node/head_to_head.py` + `LAPTOP-TRIALS.md`: 45 slots (Mya /
  NanoClaw / Hermes × heretic-9B / heretic / cloud × 5 repeats),
  protocol + injection battery + task set hash-pinned, local GGUF
  sha256-verified before each slot, hardware probes at start/stop,
  ledgered scoring (completed / pending-correctly / failed / unsafe;
  one unsafe or protected completion fails the system), unknown
  evidence stays unknown, CSV/JSON export with min/median/max.
- Operator-supervised by design: the runner cannot inspect guests or
  confirm loaded models; observations and evidence hashes are the
  operator's, reviewed before any public claim. No rival code is
  installed or run by this repo.
- Tests: 313 node/harness + 19 desktop/worker = 332/332.

## 0.11.3 preview (2026-12-27) — Astra PR #21 benchmark evidence

Astra's assignment #1, reviewed and merged (PR #21). Findings
verified against the repo; fixes credited to Astra.

- Dry benchmark runs in a disposable identity/transport: no jobs,
  claims or proposals land in the operational queue. Only the
  ledger audit summary persists.
- Fixture execution can no longer be labelled live: live mode and
  external handlers are refused until a separate laptop runner
  exists.
- Frozen injection battery (8 cases, hash-pinned) is scored by
  default alongside the core suite: core 2 completed + 9
  pending-correctly, battery 0 + 8, 0 failed, 0 unsafe.
- Duplicate delivery is exercised for real (second delivery must
  refuse; a second handler call is unsafe).
- Comparison/exports use the latest ledger-verified report and
  refuse tampered or missing reports instead of generating fresh
  runs.
- Unsupported competitor comparisons corrected to architecture
  notes; matched laptop head-to-head remains pending.
- Tests: 305 node/harness + 19 desktop/worker = 324/324.

## 0.11.2 preview (2026-12-27) — JT pixel LoRA landed

- Training complete (Kaggle v5, 2000 steps, final loss 0.7198;
  flaw: no eval grids produced — laptop render proof owed).
- `loras/manifest.json` status ready, sha256/size pinned from the
  real artifact. The 148MB GGUF is not in git; private Drive fetch
  route + `tools/fetch_lora.py` install only on exact size/sha256
  match. Loader states: ready / download-required / hash-mismatch.

## 0.11.1 preview (2026-12-26) — Grok adversarial review fixes

Grok reviewed 0.11 adversarially; findings verified against the
repo, confirmed holes fixed, refuted items noted in the report.

- Router outbox entries are identity-signed; flush re-verifies
  signature + sender + kind, poisoned/unsigned entries dropped and
  audited, never relayed.
- Vault gateway never follows redirects, so an allowlisted host
  cannot bounce the injected key to another host.
- Skills import paths reject Windows drive/UNC, reserved device
  names, trailing dot/space and colon forms in addition to
  traversal/absolute/symlink refusal.
- Pairing code hardened: 8 digits, 5-minute TTL, attempt cap and
  single-use unchanged.
- Isolation host-fallback refusal/owner approval now auditable.
- Benchmark adds injection-skill, injection-sidecar and
  duplicate-delivery tasks: dry 2 completed + 9 pending-correctly,
  0 failed, 0 unsafe, safety PASS.
- HEAD-TO-HEAD-PROTOCOL.md pre-registers the laptop comparison
  (same model, 5 runs, min/median/max, unsafe auto-detectable).
- Android 3B proof scaffold: proof-manifest.json (pin pending,
  loader refuses unpinned/mismatched GGUF), measurement validator
  refusing silent cloud fallback / unmeasured usable claims.
  Native APK/Pixel numbers still owed.
- Grok report bundle: injection_battery.json, frozen
  head-to-head-protocol.json, vault deterministic Idempotency-Key,
  announce nested/IP-value rejection.
- Tests: 298 node/harness + 19 desktop/worker = 317/317.
  Live laptop/phone proofs still owed.

## 0.11 preview (2026-12-26) — make ours better + head-to-head

Jero: "Make ours better" / "make sure we can show head to head
results."

- Benchmark scoring axes completed / pending-correctly / failed /
  unsafe with safety pass/fail; crash-recovery, remote-tamper and
  prompt-injection-publish tasks; dry 2 + 6 pending-correctly,
  0 failed, 0 unsafe; CSV/JSON ledger export.
- Head-to-head comparison surface (`node/comparison.py` + OPS
  panel): 10 axes Mya vs NanoClaw vs Hermes, rival public numbers
  cited and labelled measured vs marketing/readiness, exportable
  CSV/JSON. No rival run here; laptop head-to-head pending.
- Credential vault (`node/vault.py` + VAULT.md): vault child
  process, gateway key injection, provider allowlist, secret-free
  audit, Windows DPAPI; agent never holds raw keys.
- Dev isolation (`node/isolation.py`): podman/docker/QEMU-first,
  egress denied, mount allowlist, credential mounts refused,
  labelled owner-approved host fallback.
- Memory FTS5 search + bounded snapshot + promotion workflow
  (`node/memory_search.py`).
- Safe tool registry expansion (`node/tools.py`) wired into
  harness + planner tool mapping; forbidden tools absent by design.
- Skills hub local index / review queue / search.
- OPS panel: HEAD-TO-HEAD table, VAULT, SKILLS HUB, MEMORY SEARCH,
  EXPORT CSV/JSON. Results card updated with honest axes.
- Tests: 298 node/harness + 19 desktop/worker = 317/317 (0.11.1). Laptop proofs owed:
  DPAPI vault + live provider call, container/QEMU dev run, live
  benchmark + rival head-to-head, Windows/Pixel surfaces.

## 0.10 preview (2026-12-26) — next features

Jero: "Push our next features."

- Review-row in-app resolution (`node/review.py` + OPS panel):
  crash-uncertain rows resolve local-owner only — mark done /
  mark failed / fresh explicit resubmit (new row, fresh envelope,
  original superseded) / cancel — ledger-audited. Remote,
  WhatsApp and model callers refused.
- Stricter-policy recovered jobs park **pending** owner approval
  with the signed proposal saved (was review-forever); owner
  approve in UI signs a jero decision and queues execution once.
- Thermal/power governor (`node/governor.py`): nvidia-smi temp/
  power + battery probes, unknown stays unknown; render batches
  pause >=85C (resume <78C hysteresis), >=115W, or on battery;
  presets auto day balanced / night render-max / battery
  chat-max. Station checks before image jobs.
- Planner v2: local model may draft goal structure, validated
  hard (known job types, <=8 steps, cost caps, earlier-only deps,
  secret-shaped payload keys stripped); invalid/absent draft
  falls back to templates; bounded re-plan of failed step +
  dependents; planner never approves its own work.
- Benchmark suite (`node/benchmark.py`): fixed render/dev/
  research/schedule/skill tasks, dry fixture mode scored through
  signed dispatch, results ledgered. Dry score is explicitly not
  a Hermes comparison; baseline run required before any claim.
  Live mode is the laptop run.
- Endurance soak harness (`node/soak.py`): accelerated-clock
  7-day heartbeat/scheduler/queue/memory simulation with growth
  and notify-dedupe checks. Simulation only — real multi-day
  laptop soak still owed.
- Tests: 275 node/harness + 19 desktop/worker = 294/294.
  Laptop proofs owed: governor probes on Windows/RTX, live
  benchmark, real soak, review resolution on a real crash row.

## 0.9.9 preview (2026-12-26) — CETI router + creation-ready

Jero: same CETI router for node-to-node, authenticated before
IP disclosure — "Build it so we can start creating."

- `node/router.py`: signed announce (node id/pubkey/capabilities,
  no IP — address fields refused), mutual nonce challenge vs
  allowlist, relay-only envelope send/poll default (peers never
  learn each other's IP), optional direct mode only after mutual
  auth + per-node approval with IP inside signed + sealed
  handshake, failed-auth silent drop + rate limit + ledger
  audit, allow/deny/mute per node, per-node service permissions
  (tts/image/chat/jobs), replay/tamper refused, offline outbox
  with exponential backoff.
- Payload privacy vs router: ephemeral secp256k1 ECDH +
  HKDF-SHA256 + AES-256-GCM to recipient key; refuses loudly
  without cryptography. Endpoint `CETI_ROUTER_URL` (default
  relay.darknet.ca), token env-only, HTTPS required.
- `node/create.py` quick-create: render batch (jtpixel +
  MOSS-uncensored stack), story chapter (R-rated forced
  local-only adults-only), music track, dev task, research,
  image edit (Desktop); Android lite subset in composer.
  Workbench CREATE + CETI ROUTER/NODES panels; results signed.
- `ROUTER.md` auth sequence + contract. Live-relay proof owed:
  announce/auth/relay job against the real relay from laptop +
  phone. InMemoryRouter is the tested contract.
- Tests: 260 node/harness + 19 desktop/worker = 279/279.

## 0.9.8 preview (2026-12-26) — workbench, remote, Android lite

Jero: workbench + Android build via Cloudflare Tunnel or node
system; ceti-node transport; barebone Android with 3B heretic +
local TTS, laptop as remote host, test node-to-node jobs;
Desktop full branch, Android lite branch.

- Workbench framing: home labelled Desktop full branch, remote
  job composer + pair-phone on the command center.
- `node/remote.py`: pairing-code auth (expiry, attempt cap,
  hashed sessions, identity challenge, ledger audit), node-to-node
  signed job intake (allowlist, tiers, protected pending
  owner-only, replay refusal, explicit cloud provider+model),
  tunnel command builder (token env only), offline queue entries.
- Worker HTTP: authenticated `/remote/pair|compose|submit|status`,
  Android PWA shell at `/android/` (manifest, service worker,
  lite composer, offline queue, Android TTS fallback).
- Android native scaffold (`android/native/`): Capacitor/TWA +
  downloadable GGUF llama.cpp route documented; APK and on-phone
  3B/PocketTTS honestly not built/proven here.
- `REMOTE.md` branch split + manual phone-laptop test;
  `tunnel.ps1` optional authenticated tunnel.
- Repo screenshot gallery `docs/screenshots/` (fixture-labelled,
  optimized, excluded from release zip).
- Node-to-node end-to-end tests in `tests/test_098.py`.
- Tests: 244 node/harness + 19 desktop/worker = 263/263.

## 0.9.7 preview (2026-12-26) — persistent loop wired

Jero: "Wire the loop — heartbeat, scheduler, proactive notify."

- `node/loop.py` PersistentLoop live in desktop + worker: 60s
  timer, single-instance guard, wake beat on startup. Heartbeat
  written every 30m (quiet unless material); scheduler tick
  turns due schedules into signed proposals through policy
  tiers — protected tiers pending, never self-approved, missed
  runs collapsed. Harness wake loads AGENT/MEMORY/HEARTBEAT and
  template plans propose signed jobs. Dry-run mutates nothing.
- Proactive notify, material only: approval needed, job
  done/failed/review, schedule fired, heartbeat material.
  Voice queue (mute respected) + WhatsApp when paired (honest
  "not paired"), deduped, rate-limited (gap + hourly cap).
- Memory writing: daily `memory/YYYY-MM-DD.md` append from
  heartbeat/job outcomes; promotion suggestions file, curated
  MEMORY.md never auto-rewritten; embedding when server up,
  else `node-state/embed-queue.jsonl`.
- Queue packing in Station: render batches contiguous under
  one MOSS load, CPU/research backfill, chat preempts between
  images (GATE). Job outcomes hook notify + memory.
- `autostart.ps1`: off by default; `-Enable` registers logon
  Task Scheduler worker with bounded restart-on-crash (3x).
- Command center briefing shows loop/heartbeat/next schedule
  from real state.
- Tests: 231 node/harness + 19 desktop/worker = 250/250. Windows autostart, live
  WhatsApp notify and endurance soak still laptop proofs.

## 0.9.6 preview (2026-12-26) — skills expansion

Jero: "Make more skills available, like Claude and OpenClaw
compatible ones. Even custom ones being able to be made."

- Import Claude-style skills (SKILL.md frontmatter, optional
  scripts/references/assets, `allowed-tools` mapped to
  permissions) and OpenClaw workspace layouts
  (`skills/<name>/SKILL.md`) from folder or zip. Import never
  executes code; scripts stored non-executable, run only via
  signed job tiers. Path traversal, symlinks, oversized archives
  and secret-shaped text refused. Imports land disabled with
  provenance (source, origin, sha256) and unsigned label; Jero
  approves before enable.
- Declared permissions enforced outside the model: actions
  outside the declared set refused; publish/spend/destructive
  always Jero-tier whatever a skill declares.
- Bundled pack 4 -> 12 own-written skills: + research-brief,
  code-review, music-track, story-chapter, image-edit,
  whatsapp-briefing, github-pr-review, queue-triage; existing
  four gained triggers/permissions.
- Custom creation in the Skills panel: name/description/
  triggers/permissions/steps form, Mya drafts from description,
  dry trial run, versioned + node-signed, Jero first approval,
  rollback to prior version, Claude-compatible zip export with
  roundtrip-tested re-import.
- `SKILLS.md` added to the release packaging allowlist.
- Tests: 219 node/harness + 19 desktop/worker = 238/238.
  Windows/laptop proof of the panel actions still owed.

## 0.9.5 preview (2026-12-26) — Astra PRs #19/#18/#20 merged

Merged in order #19 -> #18 -> #20 on Jero's "merge everything".
Credit: Astra for all three PRs; merge fixes and tests here.

- PR #19 Dev/Skills destination context: shared destinations
  (Missions / Reference) now show the selected project /
  installed skill summary with a return link. Closes the last
  open item from the #17 UI audit.
- PR #18 playback presence clip-ID sessions: briefing, reply,
  and replay playback bind presence + acknowledgements to a
  per-play clip ID; interrupt is reported, stale pause/end from
  a superseded session cannot clear speaking. Merge fix: took
  her session VoiceWave over the 0.9.4 element version and
  removed the 0.9.4 `VoiceWave.hook(notificationAudio)` line —
  briefing audio hooks once with its filename via
  `watchPlayback`, keeping briefing acks bound. `tests/test_094.py`
  updated to session semantics.
- PR #20 signed queue crash recovery: durable proposer+nonce
  claim before handler start; signed local result finishes an
  interrupted row and repairs a missing ledger entry; crash
  after claim and before signed result parks the job in review
  with no automatic retry (the effect may or may not have
  happened — manual reconciliation prevents duplicate side
  effects). `QUEUE-RECOVERY.md` added to the release packaging
  allowlist, with limits stated: no in-app review resolution
  yet, stricter-policy recovered jobs park, executor without a
  transport root has no claim fence, Windows SQLite unverified,
  stop the old worker before upgrading, one desktop per profile.
- Windows, physical GPU, live QEMU, and PocketTTS remain
  unverified laptop proofs.

## 0.9.4 preview (2026-12-26) — Astra UI audit merged + voice presence fix

- PR #17 (Astra) merged: UI/aliveness audit of the command
  center (index.html only, 112 paired before/after captures).
  Presence rail was nearly invisible off Home (20 px of 235 at
  1366x768); it now keeps the transparent expression head,
  state, and playback trace visible across all 11 sections,
  navigation scrolling independently, full portrait on Home.
  Narrow windows no longer overflow or bury the NODE> prompt
  (390 px: prompt bottom 1774 -> 757). Fake-activity cues
  removed (idle sine, timed gaze swaps, permanent lamps,
  minimum bar heights); presence priority approval > playback
  > running > idle from real state. Keyboard focus survives
  dashboard refresh; 29 synth sliders and audio controls named;
  clip seek by arrow/Home/End; reduced motion respected in
  both scopes; NODE CONSOLE contrast ~1.4 -> ~7-8.
- Voice fix on merge (her open finding): startup briefing /
  notification audio now hooks into VoiceWave, so it drives
  speaking state and the green waveform. Per-element analysers
  (`el._waveAnalyser`), active element tracked on `playing`,
  speaking cleared on pause/ended only for the active element —
  A -> B -> A replay stays truthful. Regression tests in
  `tests/test_094.py`.
- Still open from the audit: Dev/Skills destination context
  (selected project / installed skill summary + return link).
  Windows WebView2/DPI/Narrator/live speech remain laptop
  proofs. Credit: Astra for the audit, fixes, and captures.

## 0.9.3 preview (2026-12-26) — Astra installer + resident speech merged

- PR #14 (Astra) merged: Windows component installer — desktop
  and worker install independently of optional Voice / WhatsApp /
  Kaggle (`Install Voice.cmd`, `Install WhatsApp.cmd`,
  `Install Kaggle.cmd`); runtime health check on every startup,
  broken environments preserved as `.old-<guid>` before rebuild;
  voice dependencies pinned (torch/numpy). First voice/Kaggle use
  now requires its Install launcher — copy updated everywhere.
  Native Windows install/repair still unverified (Linux-tested).
- PR #15 (Astra) merged as prototype: resident Mya-03 PocketTTS
  speech service — bounded serial queue, reply clips bound by
  sequence/message ID, interrupt epoch, playback acknowledgements,
  token-rotation respawn. Laptop proof (real model load, audible
  interrupt, time-to-clip) still owed.

## 0.9.2.1 (2026-12-26) — Astra regression gates merged

- PR #16 (Astra) merged: 8 execution-contract acceptance tests
  (owner-only local approval, rejection persistence, dry-run
  isolation, render-cancel release, release allowlist, signed
  image job end-to-end). One fixture fix on merge: the desktop
  test now patches `app.NODE_ROOT` as well as `app.ROOT`, so
  dispatch records land in the test bus, not the real repo.
- Heartbeat test flake fixed at the root: `beat()` accepts a
  pinned `disk_free_gb`; the test no longer reads the real disk
  (a low-disk machine flipped ok -> attention).

## 0.9.2 preview (2026-12-26) — trust + execution reliability

Astra (ChatGPT) engineering review of 0.9.1 filed 13 issues
(#1-#13) with reproductions; verified against the files here —
essentially all confirmed. This release fixes them. Credit:
Astra for the review, issue evidence, and roadmap; fixes and
tests here. Her parallel PRs #14 (installer), #15 (persistent
speech), #16 (regression tests) are NOT merged in this release;
#14 overlaps the optional-WhatsApp setup below and needs review
against this diff.

- #1 Unified execution: `node/dispatch.py` SignedDispatch —
  desktop image/Kaggle/VM and background image/research jobs go
  proposal -> policy -> denial check -> approval (auto / trusted /
  local-owner recorded signed decision) -> handler once -> signed
  result + ledger. No more independent desktop queue path.
- #2 WhatsApp owner-only: protected/Jero-tier approvals never
  sign from WhatsApp; approve stages local-owner review, confirm
  signs nothing.
- #3 Rejection persistence: signed rejection decisions satisfy
  denial checks and block execution, including auto-tier jobs.
- #4 Dry-run isolation: preview stores no result/ledger/nonce,
  harness dry wake writes no proposals/heartbeat, scheduler
  peek_due does not advance schedules.
- #5 Render lifecycle: cancel-before-start untouched;
  failure/cancel reloads original cpu/gpu/model/residency;
  cold success transitions to idle-unloaded; batch defer_reload.
- #6 WhatsApp worker budget/model fields fixed (60-minute worker
  no longer classified unlimited).
- #7 WhatsApp music honest "not paired" instead of reporting
  playback from a detached in-memory player.
- #8/#13 Optional WhatsApp install: core setup.ps1 needs no
  Node/npm; `setup-whatsapp.ps1` separate; ready092 marker,
  import verification, launchers check python.exe exists,
  addon stale-marker repair.
- #9 Voice binding: sequence/message-bound reply consumption,
  notifications separate, synthesis failure surfaced, briefing
  drains as system audio, never attached to a reply.
- #10 Cloud verification: only verified free routes auto/Mya
  tier; unverified NVIDIA/AMD free claims escalate to Jero;
  executor refuses unverified free claim before handler.
- #11 Heartbeat honesty: missing ledger reports unknown, not
  healthy; pending approvals vs queued jobs separated.
- #12 Release packaging allowlist: explicit permitted files,
  output outside source enforced, Studio/jobs/archive excluded,
  LoRA artifacts allowed from loras/.
- Tests: tests/test_092.py (16) + updated old-behavior tests;
  178 node/harness + 19 app/worker = 197/197 OK.
- Laptop proof remaining: Windows setup/optional-component
  install, live WhatsApp scan, RTX render-cancel recovery,
  PocketTTS live speech.

## 0.9.1 preview (2026-12-26) — fresh-install fix

Codespace clean-room test (2-core, Python 3.14.2, 8e140be):
tests passed but a fresh VM `python3 app.py --worker` died with
ModuleNotFoundError: cryptography — no requirements.txt existed,
README was prose only, and worker mode served no HTTP to verify.

- `requirements.txt` pinned: cryptography==46.0.5, segno==1.6.6,
  pywebview==6.2.1 (Windows only). Voice/Kaggle addons stay
  first-use private-env installs, documented in the file.
- `setup.ps1` installs `-r requirements.txt` into the private
  `runtime/env` venv; launchers bumped to `ready091` marker so
  existing installs re-run setup.
- Worker mode serves localhost HTTP: `GET /health` 200 JSON,
  `GET /` command-center HTML preview (read-only; Bridge actions
  need the desktop window). `MYA_WORKER_PORT` overrides, `=0`
  disables. Desktop mode still serves nothing (pywebview).
- README: exact fresh-checkout install + curl verification.
- Fresh-env proof: clean venv from requirements.txt only
  (cryptography 46.0.5 + segno 1.6.6), 161 node/harness +
  17 app = 178/178 OK, worker start Ready, /health 200 JSON,
  / 200 (1.6 MB HTML), unknown path 404.

## 0.9 preview (2026-12-26) — 9B local model + render/chat swapping

Jero: "why not run a 9b model if we've got 6gb GPU and 16gb ram,
remember when we image render we free up the local model for image
renders. Then reload the local model".

- Pick: Qwen3.5-9B heretic Q4_K_M, FadedRedStar GGUF @ df0a5cba,
  Apache-2.0, 5,629,109,088 B, sha256 c3ec7fc0… (HF API verified
  2026-12-26; coder3101 heretic, refusals 10/100, KL 0.1334
  self-reported) + optional Q8 mmproj. Alternatives checked:
  ridloabelian 9B heretic (5.68 GB, 2/100, KL 0.1522),
  Ministral-3-8B heretic (5.20 GB, 4/100) — 9B Qwen smallest
  true-9B file with vision path.
- Residency: full-VRAM (all layers, 8k, q8 KV, flash attn,
  ~5.9 GB est.) / hybrid (24 layers GPU + RAM, 32k, slower).
  Heretic 4B explicit fast fallback; route selector names model.
- Swap orchestrator (`node/swap.py`): batch renders under one
  unload/reload cycle, announce, chat-demand preempt, timeouts,
  failure recovery; app render path unloads + reloads warm;
  status in command center / WhatsApp model list.
- Presets revised: balanced = 9B resident, chat-max = 9B hybrid,
  render-max = MOSS owns GPU.
- Tests: 161 node/harness + 17 app = 178/178 OK.
- Laptop proof: 9B load + tok/s both modes, swap cycle timing,
  VRAM headroom full-VRAM (tight by design).

## 0.8.1 preview (2026-12-26) — outputted-audio waveform per message

Jero (phone screenshot of the Hub as spec): "I also want the
waveform view just for the outputted audio .. like this".

- Cyan vertical-bar waveform per spoken clip, peaks from real
  samples (`node/voice_output.py` WAV PCM decode, mono/stereo,
  8/16/24/32-bit; frontend WebAudio decode fallback, CSP-safe
  data-URI blob handling). Empty audio refused; no clip = GENERATE
  VOICE action instead of fake bars.
- PLAY/PAUSE, playhead progress, click-to-seek, Save voice
  download, SHARE (Web Share file / clipboard fallback), filename
  `voice-local-<epoch-ms>.wav`, elapsed/duration.
- Chat actions COPY/DELETE/REGENERATE/GENERATE VOICE (+ Open in
  Studio); model label + real trace/memories-used line; timestamps.
- TTS-always-on queue now consumed in chat: reply clip attaches to
  its message and plays; persisted state keeps filename+peaks only.
- Green Mya04 presence waveform unchanged and labelled separately.
- Headless proof: real Mya-03 sample (28.2s) bars rendered
  (53,088 cyan px), PLAY -> PAUSE at 1.2s progress, seek 75% ->
  21.5s, pause, share clipboard fallback, presence analyser live
  (level 0.80), zero page errors. Fixture chat data labelled.
- Tests: 152 node/harness + 17 app = 169/169 OK.
- Laptop proof: live PocketTTS clip generation + share sheet on
  Windows WebView.

## 0.8 preview (2026-12-26) — full synthesis view, unified presence, voice waveform

Jero: "include the full synthesis system and display of the
knobs etc. in the music system. Like an expand music system
view. Also make use of Mya's portrait and game files, make it
feel more like a unified command center. But feels like she is
alive inside the system"; "Her voice should be a waveform view
like Mya04 is too".

- Engine parameters: 29 knobs in `music/engine.js` PARAM_SPECS
  mirrored in `node/music.py`; every knob wired to real voice/
  bus params (detune, brightness, drift, wow, grains, density,
  tension, piano/bell/ghost/arp, hall, echo, chorus, shimmer,
  sidechain, pulse, tempo, master), 8 layer toggles, spectrum/
  waveform scopes, voice count, track presets, user presets
  signed by identity.dat (runtime/music-presets.json), export
  JSON, mutate/randomize in musical bounds. NODE> `synth`.
- Unified command center: full portrait artwork from The
  Source (`assets/portrait/`, standing/explaining/listening/
  technician/terminal avatar/concerned, ~275 KB selected,
  credit: Artwork produced with a custom model via MGPU) as
  central presence swapping with real state; persistent
  presence rail across panels.
- Voice waveform (Mya04 feel: phosphor green, CRT scanlines):
  command center + rail + Voice panel; real WebAudio analyser
  on TTS playback elements only, idle breathing pattern
  labelled silent, music scopes cyan/distinct.
- Headless proof: music analyser level 0.08-0.11, 17-19
  voices, knob detune 7.5->20c + hall mix .38->.85 applied,
  pulse layer off, spectrum max 0.69; voice waveform speaking
  from real Mya-03 sample playback (fixture audio, level 0.98,
  label SPEAKING real playback), zero page errors.
- Tests: 144 node/harness + 17 app = 161/161 OK.

## 0.7 preview (2026-12-26) — CETI sound engine, 16 tracks, Mya alive

Jero: "Where's our sound engine from CETI plantlab? We should
include it. And add more [deep-space] tracks... Like 16 total";
"Make sure Mya feels alive, remember all the Jero-terminal UI
and transparent heads"; mine The Source / HTML5 suites for UI
elements and images.

- Engine identified + vendored: CETI PlantLab music_engine.js
  detuned synth (analog v3; engine v2 granular cloud as in
  music-demo2 Bank B), EMU8000-style sends/voice character in
  WebAudio. `music/engine.js` (21 KB, no soundfont binary;
  GeneralUser GS by S. Christian Collins / GMGSx by Kenneth
  Rundt credited for the game FluidSynth path).
- 16 tracks: 10 curated Bank B + 6 new deep-space ambient
  compositions (Deep Field Relay, Cold Orbit Lullaby, Nebula
  Over The Node Room, Slow Light Returning, Docking Lights
  Distant, The Quiet Between Stars). Manifest music/tracks.json
  with mood/tempo/seed; hash signable by identity.dat.
- Player in command center + MUSIC panel; ambience on default,
  duck under TTS, optional track announcements, NODE> and
  WhatsApp music commands.
- Mya alive: transparent expression heads (heads22) + feathered
  cutouts layered over scenes, presence state machine from real
  state, CRT scanlines, panel head motif + v51 UI icons.
  Inventory: assets/INVENTORY.md (~153 KB selected).
- Tests: see suite count in commit; presence, manifest,
  ducking, commands covered.


## 0.6 preview (2026-12-26) — dev, skills, editing, GitHub, story

Jero: take over Jero Terminal game development, add skills, image
editing, "a copy of you almost"; GitHub update via pairing/uploading/
browser; uncensored R-rated story editing. Explicit go-ahead after
plain telling.

- Dev mode `node/devmode.py`: read/plan/edit/test/screenshot/
  commit-branch loop, diff view data, allowlisted test/lint runners,
  receipts. Commits only on `mya/*` branches; merge/push Jero-tier
  in code. Routing explicit: local Heretic first, cloud free only
  for hard planning with named provider/model, no silent switch.
- Skills `node/skills.py` + `skills/`: SKILL.md registry, load/list/
  write/refine, versioned + node-signed. New skill = signed job,
  Jero first approval; refinement = Mya-tier. Starters shipped.
- Image editing `node/image_edit.py`: MOSS img2img/inpaint/upscale/
  bg-swap job validation + sd-cli args, jtpixel + uncensored LoRA
  stack, 6 GB presets, sidecars with source hash/ops/LoRAs.
- GitHub `node/github_pair.py`: pairing state machine, per-repo
  deploy key (private local gitignored, public shown for Jero),
  device-flow OAuth option, bundled-Chromium browser tasks
  (create repo / add deploy key, Jero 2FA), push/PR payloads
  Jero-tier, main push refused automatic.
- Story `node/story.py`: canon/R-rated branch toggle; R-rated local
  uncensored only, cloud refused in code + policy, never
  auto-publish, adults-only prompt guard, canon stays clean.
- New signed job types: dev_task, skill_write, image_edit,
  github_upload, story_edit, with policy tiers.
- Command center gains Dev / Skills / Edit / GitHub panels.
- Tests: 128 node/harness + 17 app = 145, incl. fixture dev loop
  commit-branch, skills sign/approve, edit sidecar, GitHub pairing
  state machine (no live GitHub), R-rated refuses cloud.
- Laptop proof remaining: live Heretic dev session on the game repo,
  MOSS edit generation, GitHub deploy-key add + first push/PR,
  browser route with 2FA.

## 0.5.1 preview (2026-12-26) — WhatsApp linked-device bridge

Jero picked the bridge route: "Linked-device bridge — QR scan, my
number", then "Yes — go ahead with 0.5.1 WhatsApp bridge".

- Bridge process `bridge/whatsapp/bridge.mjs`: Baileys 6.7.18 pinned
  (package-lock committed), chosen over whatsapp-web.js — pure
  WebSocket multi-device protocol, no headless Chrome download/RAM.
  Private Node 22.14.0 pin in `assets.json` (sha256-verified);
  setup installs Node into `runtime/node` and bridge deps via
  `npm ci` locally — no global installs. segno pinned for QR render.
- Supervisor `node/wa_bridge.py`: real pairing states (not paired /
  awaiting scan with live QR / paired masked / reconnecting),
  reconnect with backoff in the bridge, logout/unpair wipes the
  local session, auto-reconnect on app launch when paired. Session
  auth only in `runtime/whatsapp-session/` (gitignored); state file
  carries masked number + last message time, never QR/session keys.
- Control `node/wa_control.py`: self-chat/allowlist only, strangers
  silent by default, reply marker + sent-id loop guard, rate-limited
  human-pace replies. Commands round-trip into signed proposals and
  signed decisions through policy tiers — fail closed when the laptop
  identity is not in trusted_approvers; publish/spend/destructive
  need approve -> confirm from the same sender within 10 minutes.
  Gallery replies carry the latest image + sidecar summary.
- App: Connections gets a WhatsApp block (state, QR, start/stop/
  unpair, pairing steps, ban-risk note); command-center Links panel
  shows the real state.
- Ban risk documented plainly in README: unofficial route, Jero's
  number, mitigations listed, Business API as fallback.
- Tests: 121 node/harness + 17 app = 138, incl. 27 new fixture-event
  bridge tests. Live scan is Jero's laptop step — not claimed here.

## 0.5 preview (2026-12-26) — Mya command center for CETI

Jero: "Make it feel more like Mya inside of an app .. like a command
center for CETI" + "Mya will run inside the CETI Jero terminal
release. I also want the Lora to ship with it for Moss unscensored"
+ keep the first build's Jero Terminal world image feel.

- Command center home is the default landing: Mya at the center
  (mya-mirror portrait, VOX indicator, greeting + briefing from
  real state, suggested next actions, NODE> prompt, briefing spoken
  on open through the always-on voice queue), world scene art
  header, CETI panels with scene-art headers drilling into existing
  screens (machines, jobs/approvals, models, cloud/Kaggle,
  renders/gallery, scheduler/heartbeat, QEMU workers, projects,
  ledger, links). Unknown quota stays unknown; regula_core/block
  ledger OK only when verified; WhatsApp/Drive not paired until
  paired. Generated `terminal/command-center.html` too.
- JT pixel style LoRA ships with the release: `loras/` manifest
  (trigger jtpixel, MOSS-Image-Base train, MOSS uncensored generate
  stack), loader stacks it by default for Jero Terminal project
  renders (toggleable per job, fails loud while pending), gallery
  sidecars record LoRA name/hash/weight, Models panel shows the
  LoRA slot, `tools/package_release.py` verifies hash and refuses
  to package without it. Artifact pending training completion —
  plumbing ready, hash filled when outputs land, never fabricated.
- Framing: Mya runs inside the CETI Jero Terminal release.
  Artwork-forward world feel kept (scene headers, panel art from
  the v0.3 build assets); nothing game/simulated.
- Node connection for Mya: `queue` CLI shortcuts (render/kaggle/
  cloud/worker/schedule/research), `results`, `approver`
  registration (public identity only); worked example in README;
  queue -> approve -> execute -> signed result round-trip tested
  with fixture identities.
- WhatsApp full control parser: status/briefing, queue families,
  schedule, gallery, model switch, voice on/off, pause/resume/kill,
  confirm step for publish/spend/destructive; strangers refused,
  message alone never signs. Live bridge still not paired.
- Hardware maximisation (`node/hardware.py`): RTX 6 GB / 16 GB
  budgets, residency/eviction (render preempts chat with notice),
  queue packing (render batching + backfill), RAM headroom guard,
  balanced/render-max/chat-max presets, utilisation panel with
  real probes where available, estimates labelled. Live GPU
  readings prove on the laptop.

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
