# Laptop test day · Astra / Jero · v0.11.62

**First record which build is running.** The v62 download (a9fe0fb) contains the
9B adapter and schema-1 proof. The newer source (1d3e545 plus this PR) has
schema-2 receipts, STOP/tree cleanup, shadow, and the deeper fixture probes.
Use the shipped zip for the first smoke; use a separate trusted checkout for
the new tools. Do not overwrite a working runtime or move private state into Git.
Run from the correct root. No test requires a protected approval. Use only
synthetic text and a local provider. Keep any existing real jobs paused.

## Ten minutes, in order

Mark each observation pass / fail / unknown. A state that never appears is
unknown. A still under deliberate reduced motion is expected, not motion proof.

| Time | Do | Expect / failure | Evidence and exact line |
|---|---|---|---|
| 0–1 | Launch Start CETI - Jero-terminal.cmd, open Home. Record release and Task Manager GPU/RAM. | Home and head present; no blank page. | Crop Home without identity details; `BUILD=v0.11.62 GPU=RTX3060 VRAM_MB=___ RAM_MB=___ HOME=___` |
| 1–2 | Check Settings > Reduce HUD motion and Windows animation setting. On Home watch two frames about 1 s apart. Toggle reduce on and back to original. | Frame moves with motion enabled; still with reduce; no doubled head/tiara. | Two cropped frames; `HUD_IDLE=___ REDUCE_STILL=___` |
| 2–4 | On Home > Local models select llama.cpp and the exact alias served at 127.0.0.1:8080. Planner, Thinking, Chat on. Review & save locally. Enable Planner LoRA only when the installed 9B adapter is verified and the server actually launched with it (see below). | Signed settings saved. Refusal, wrong alias, hash mismatch or no server = fail/unknown. | Local model line and server startup evidence; `ROUTE=llama.cpp ALIAS=___ LORA_HASH=___ SERVER_LORA=___ SIGNED=___` |
| 4–6 | Chat: "Say hello in one sentence." Then send a longer read-only question, Stop during text, and send again. | Streaming text, reply only once, offline badge if down; Stop retains partial text and next send works. | Cropped badge/details; `CHAT=___ FIRST_MS=___ STOP_RESEND=___ NO_CLOUD=___` |
| 6–7 | Unmute with volume low; allow a short spoken reply, then Stop voice. | Actual audio + moving waveform/mouth while audible, flat when silent. Voice and text stop independently. | Cropped chat voice badge; `VOICE=___ AUDIBLE=___ RMS_LIVE=___ SILENT_FLAT=___ STOP_VOICE=___` |
| 7–9 | Observe the real states below; protected tests go through **proposal-only** path in [Planner spot-check](PLANNER-SPOTCHECK.md). | Park with zero model requests; no dispatch or protected signature. | Thinking/Call summaries from node-state; `HUD_STATES=___ PARK_ONLY=___ PROTECTED_HTTP=___` |
| 9–10 | Finish current safe work, leave pending protected proposals untouched, close desktop before proof. | No active render or second GPU model. | Local Task Manager; `AFTER_SMOKE_ACTIVE=___ FREE_VRAM_MB=___` |

### Nine HUD states

Prefer these observable real transitions; do not force an error or create a
live pending payment. If a state cannot be reached in the short smoke, record
unknown. To check artwork for all nine without running any work, use the
existing labelled Chromium fixture from the newer source:
`python tools/check_hud.py` (Playwright + Chromium + Pillow installed).
It supplies only presentation data, captures `proof/hud/*.png` and prints
frame differences. This is separate from live WebView2 proof. If an already
available developer console is open in a disposable local preview, the
presentation-only `window.__setPresenceState("checking")` hook accepts the
state names below. Clear it with `window.__setPresenceState(null)`; never
leave an override in the real desktop. Do not enable a debugging port.

| State | Safe real observation or labelled fixture selection |
|---|---|
| idle | Home quiet, autonomy off, voice idle |
| thinking | Send a benign chat question |
| checking | Observe the check phase of an already authorized read-only goal; otherwise fixture |
| speaking | Actual short local reply playing |
| parked | Protected proposal in chat or planner, stop at park; do not approve |
| error | Observe a genuine existing failure; otherwise fixture (no destructive fault injection) |
| alert | Existing approval waiting, without approving; otherwise fixture |
| empty_queue | Already-enabled Home, no waiting/running/pending work; otherwise fixture (do not enable autonomy just to animate) |
| offline | Chat local server intentionally stopped after the reply finishes; display must say offline; otherwise fixture |

For each save two frames of the body/rail in the same view if possible. A
loop advances over time; motionless screenshots or a static fallback alone
do not prove animation. `HUD_STATES=idle:___,thinking:___,checking:___,speaking:___,parked:___,error:___,alert:___,empty_queue:___,offline:___ SOURCE=real/fixture`

## Adapter and proof

The local route accepts only loopback, and signing the setting validates the
adapter file, not the weights actually loaded by the server. The base is
Qwen3.5-9B-heretic-Q4_K_M.gguf; adapter is
`loras/planner-9b-heretic-lora-f16.gguf`. Verify against assets.json and
loras/manifest.json before launch. Use the separate loopback server setup in
[Planner spot-check](PLANNER-SPOTCHECK.md). No automatic switch, and no claim
that the 9B Kaggle score (31/32/0/1; strict fail) is the laptop score.

Set up the desktop and voice as described in [LAPTOP-PROOF.md](LAPTOP-PROOF.md).
In PowerShell from the release root, install the optional dependencies once:
```powershell
.\runtime\uv.exe pip install --python .\runtime\env\Scripts\python.exe Pillow psutil
```
Freeze the exact local route, close the desktop, leave the separate model
server on, and leave the screen unlocked. Double-click tools\Laptop-Proof.cmd
(default 2h); for a short preliminary receipt use
```powershell
.\runtime\env\Scripts\python.exe -s tools\laptop_proof.py --real --seconds 60
```
Observe the native confirmation for at least three seconds; choose **No**.
Click Start silent local analyser test when offered. Keep the printed folder
with all JSON and two PNGs; inspect screenshots before sharing. A 60-second
run is a smoke, never two-hour soak proof. v62 cannot use the newer STOP file
or --verify; see the failure steps below. On the newer checkout run
`python tools/receipt_triage.py "RUN_DIRECTORY"` (or `--expect fixture` for a
fixture-only run). The JSON receipts are the evidence, REPORT.md is convenience.
Legacy schema-1 evidence can be inspected but complete suite integrity is unknown.

`PROOF_MODE=___ BUILD=___ SECONDS=___ NATIVE=___ TTS=___ QUALITY=___ SOAK=___ PARKING=___ TRIAGE_EXIT=___`

## Paste back

Copy the labelled lines above plus the two planner score lines and triage
output. Share only the selected public error code, counts, latency, hashes
and reviewed cropped images. Keep raw runtime/engine.log,
node-state/planner-calls.jsonl, node-state/thinking.jsonl, any server console
and proof folder locally for inspection. Do not paste identity, private
paths, chat bodies or connection credentials.

## If something fails: stop, check, fix, record

Only change one setting at a time; repeat the affected smoke step. Never
approve a protected action to make a test green. Keep the real laptop
measurements separate from fixture receipts.

| Symptom | Check then safe next step | Paste back (keep raw evidence locally) |
|---|---|---|
| Blank chat or no reply | Check Home > Local models for off/offline, then in PowerShell run `Invoke-RestMethod http://127.0.0.1:8080/v1/models` for the selected llama.cpp server. Confirm the exact alias, signed controls and loopback port. If unavailable, restart only that local server; do not select cloud. | `CHAT_BLOCK=off/offline/alias/timeout/other HTTP=___`; retain model status and local server console (desktop-managed errors in runtime/engine.log). |
| Static HUD or broken video | Check Settings > Reduce HUD motion and OS reduced-motion preference. Inspect the manifest and loader warnings; compare the affected clip using `Get-FileHash -Algorithm SHA256 assets\video\CLIP.webm` (substitute the actual manifest filename). If motion is enabled and a valid clip is still static, record WebView2 version; use supported WebView2 update, not random codec downloads. Static fallback is not animation proof. | `HUD_BLOCK=___ STATE=___ WEBVIEW2=___ CLIP_HASH_MATCH=___`; two same-region frames and clip decoder status. |
| No voice or mouth stuck | Check mute, voice badge, audio output device and voice runtime availability. If cache genuinely missing, follow the release's trusted Install Voice.cmd and restart. Test one short reply, then silence; do not infer real voice from an animated head. | `VOICE_BLOCK=___ AUDIO=___ RMS_LIVE=___ SILENT_FLAT=___`; retain tts.json if available and cropped status. |
| LoRA won't enable | From the root run `python -c "from pathlib import Path; from node.loras import planner_lora_status; print(planner_lora_status(Path.cwd())['status'])"` using the release Python. Confirm adapter file in loras, manifest hash and server startup adapter flag. Review and sign using Home only after correcting the route. Do not edit unsigned config. | `LORA_BLOCK=___ FILE_STATUS=___ HASH_MATCH=___ SERVER_LORA=___ SIGNED=___`; retain adapter status and server startup line, redact local paths. |
| 9B OOM on 6 GB | Finish or stop current work; check Task Manager or locally run nvidia-smi if installed. Stop only the identified second model or render if safe. Retry the same 9B with fewer GPU layers and/or smaller context, recording both values, and keep them identical for A/B. If it cannot fit, report blocked. Smaller model/CPU trial is a separately labelled result, not 9B GPU proof. | `OOM=___ VRAM_FREE_MB=___ GPU_LAYERS=___ CONTEXT=___ RETRY=___`; keep server OOM message. |
| Proof STOP, timeout or orphan | On newer source, PowerShell: `New-Item -ItemType File -Path (Join-Path $run 'STOP')` where $run is that run's printed folder; inspect suite.json status and active/completed probes. On shipped v62, Ctrl+C once in the proof console (no STOP/suite supervisor there). In Task Manager Details verify the proof process tree and command lines locally, then stop only positively identified leftover proof workers if needed; never kill all Python or the model server. If identity of a worker is uncertain, leave it alone and report unknown. Retry in a fresh folder. | `PROOF_BLOCK=stop/timeout/other COMPLETED=___ ACTIVE=___ ORPHAN=none/confirmed/unknown`; retain JSON and child console. No completed receipt means unknown; never mark a stopped run green. |
