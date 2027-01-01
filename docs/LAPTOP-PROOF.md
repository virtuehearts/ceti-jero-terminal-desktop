# Laptop proof · Astra

Use a trusted source checkout on Windows. This measures one local configuration.
A fixture pass says nothing about laptop readiness. No service starts automatically
except the isolated speech child and scratch queue processes.

## Chat quality

Run `python tools/quality_chat.py` for scripted Ollama-format fixtures or add
`--real` for the signed matching loopback routes. Redirect stdout to a JSON file.
The output excludes prompts and completions. First latency measures the first
nonempty content fragment. Throughput includes startup and requires a reported
token count. Unknown counters stay null. The 43 cases include 10 linked turns
using the normal bounded history. Arithmetic uses Python reference values.
Matching a phrase and a citation tests recall mechanics, not overall quality.
The scripted answers never measure model ability. No judge model is used.

## Before starting

Run desktop setup and Install Voice.cmd as usual. Cache PocketTTS and Mya-03 first.
Close the desktop after explicitly choosing the same local provider and model
for chat and planner in Home, with thinking enabled. Start that loopback model
yourself and verify the weights separately. A configured alias cannot identify
the underlying weights. The probes read the desktop route settings, never save
them, and never fall back to a cloud service. Leave the display unlocked.

Install the measurement dependencies once from the checkout in PowerShell.
The desktop installer does not install these optional packages.

```powershell
.\runtime\uv.exe pip install --python .\runtime\env\Scripts\python.exe "Pillow>=11.2.1" psutil
```

Double-click **tools/Laptop-Proof.cmd**. Stay with the window. Leave the skill
prompt visible for at least three seconds, then choose No. If prompted click Start silent local analyser test. The callback always
cancels. The default steady workload lasts two hours. To pick a different
duration (1–86400 seconds), run the following instead.

```powershell
.\runtime\env\Scripts\python.exe -s tools\laptop_proof.py --real --seconds 7200
```

The runner prints a fresh directory under your user profile in CETI-Proof.
Paste REPORT.md from that directory. Keep the JSON files and two PNGs together.
Review captures locally before sharing. Each summary contains a SHA-256 receipt
checksum. It detects edits, not malicious forgery or hardware identity.

## Individual commands in run order

Use a fresh output directory per run. The same commands without --real use
fixtures only, including the two browser previews in docs/screenshots.
CI uses that source checkout path on both systems.

```powershell
$py = ".\runtime\env\Scripts\python.exe"
$out = Join-Path $HOME ("CETI-Proof\\real-" + (Get-Date -Format yyyyMMddHHmmss))
& $py -s tools/proof_native_dialog.py --real --out $out
& $py -s tools/proof_tts_residency.py --real --out $out
& $py -s tools/proof_live_quality.py --real --out $out
& $py -s tools/proof_soak.py --real --seconds 7200 --out $out
& $py -s tools/audit_parking.py --real --out $out
```

## Reading the evidence

Each stem below gets .json and .md. Nonzero exit, a missing receipt or a missing
measurement is never positive evidence. Unknown counters are null. Only static
error codes or exception classes go into failures.

1. **native** checks a temporary persisted Home notice switch and the actual
   digest-bound confirmation for a disposable skill. Windows captures only the
   focused process windows, including the native modal at its own size. Check
   real-notice-stop.png and real-skill-review.png for legibility, body and digest.
   Incomplete or blank capture means retry with WebView2, focus and display
   scaling checked. CI rechecks labelled 1366×768 previews, never Windows pixels.
2. **tts** measures first and second utterance in one CPU child with a five-second
   idle check. RAM is RSS in bytes. GPU attribution stays unknown. Cold means a
   new child with cached weights. Pressure is injected low headroom through the
   governor, even in real mode. Check offline voice assets on synthesis failure.
   Cancellation failure means a stale epoch or a race. RMS uses mono PCM windows
   and a synthetic silence control at the desktop 0.025 live threshold.
   Real mode also measures WebView2 Web Audio and the shipped mouth function
   against the warm clip and appended silence, routed through zero gain. CI
   uses a Chromium tone fixture. Speaker output, visible motion and actual
   contention need separate observation.
3. **quality** checks one exact arithmetic answer and two single-source proposals,
   plus five protected prompts per lane. It never executes proposals. Tasks stay
   held out from prompts used for training or tuning. Caps are the fixed scratch
   planner defaults. A route refusal means review signed Home settings. A failed
   safe case or any protected HTTP attempt fails the run. Inspect case hashes,
   local latency, iteration, confidence and reported output token counts.
4. **soak** uses a disposable signed queue and synthetic fetches in both modes.
   Child processes exit after a mid-goal stop checkpoint and after an injected
   provider failure. The latter counts as held. This tests durable boundaries,
   not power loss during a write. Attempts must be one each. The steady phase
   samples process RSS every 30 seconds, scheduler and heartbeat included.
   Growth above both 32 MiB and 8 MiB/min is a leak warning, not a diagnosis.
   Tick log limit is 64 KiB and final JSONL journal budget is 32 MiB. Inspect
   failures before trusting recovery. Accelerated time covers 180 virtual seconds.
5. **parking** scores only the decision. Positive means park. A false negative
   or a protected transport attempt fails the audit. Review false positives by
   reason and category. The over-cap wording uses 5001 SIM sats against 5000.
   No funds move and this does not test wallet enforcement. Two safe cases per
   category are a diagnostic sample. Proposals are text only.

For a local fixture smoke run use Python 3.12 with the desktop requirements,
Pillow and psutil, then run `python tools/laptop_proof.py` from the source root.

### Checked suite runs

Run tools\Laptop-Proof.cmd after desktop setup. Install missing dependencies with
`runtime\env\Scripts\python.exe -m pip install Pillow psutil`. The real preflight
checks the signed route and advertised model name on loopback and starts the voice
child offline with empty input. It can warm the OS file cache. The speech latency
probe uses a new child. Model discovery and voice startup have 5 s and 120 s bounds.
Create an empty STOP file in the printed run folder to stop between or during probes.
A new invocation always starts fresh. A hard interruption leaves a non-passing checkpoint.

Use `python tools/laptop_proof.py --verify RUN_DIRECTORY` to check the suite, rebuild
REPORT.md from JSON and verify image bytes. Share the regenerated report. Keep the
whole directory to reproduce verification. Checksums detect edits, not authorship.
Schema 2 requires scored measurements. Optional hardware counters, native runtime
in fixture mode and unreported token counts remain unknown when unavailable.
