# Mya’s action portraits

Artwork produced with a custom model via MGPU

Run `python tools/slice_emotions.py SHEET` with the original 1152×1536 sheet and ImageMagick 7. The 224px WebP crops retain the original tiara and eye line. No sheet or phone capture ships. The desktop file stages only the named sprites next to the temporary page, and the worker serves only the 16 named files. The rig requests each image on demand. Missing portraits leave the original head in place.

The rail uses a 128px stage on desktop and a compact stage on narrow screens. The briefing copies the same canvas. A six-second clock drives the breathing transform, ponytail strips, eyelids and expression cues. Changes fade down through neutral with only one face rendered. An alert cuts in. Hidden tabs cancel the animation frame, and reduced motion holds a still. Only measured, enabled, unmuted speech at RMS ≥ 0.025 drives the speech overlay.

| Observed state or transition | Expression |
|---|---|
| Idle or empty | Neutral |
| Running, thinking or checking | Determined |
| Job starts or local chat sends | Excited for up to 1.3 s |
| Job completes or local reply succeeds | Joy |
| Ledger changes to verified | Smug |
| Pending approval | Worried |
| Review, conflicting memory or no match | Confused |
| Protected action parked | Fear |
| Policy refusal or block | Anger |
| Withheld input or invalid configuration | Disgust |
| Alert without pending approvals, or newer WhatsApp message timestamp | Surprise |
| Error or failed job | Sadness |
| Five minutes idle | Tired |
| Setup checklist visible on first snapshot | Shy |
| Newly offered suggestions or chat proposal | Mischievous |
| Successful reply to thanks or positive feedback | Love |

A current refusal, park or error takes precedence over transient celebration. Event reactions expire after six seconds unless superseded. No prompt is saved by the rig. Thanks recognition uses a short anchored phrase list. Job detection depends on dashboard snapshots.

## Chromium fixture evidence

Run `python tools/check_emotions.py` with Playwright Chromium installed. Set CHROME to select a local executable. Both HUD CI runs also invoke this check. The file-based desktop uses a disposable loopback model fixture. Pixel sampling uses the same JS renderer and images over same-origin loopback because file canvases restrict readback.

[Frame counts](fixture-frames.json) list selected emotion, changed pixels at 3000 ms, 6000 ms and 5999 ms relative to zero. Each comparison covers 50,176 pixels. All 16 selected correctly and matched exactly at 6000 ms.

[Home](fixture-home.png) · [Send](fixture-send.png) · [Working](fixture-working.png) · [Narrow](fixture-narrow.png) · [Done](fixture-done.png)

Real laptop WebView2 frame pacing, 9B inference and PocketTTS mouth sync remain unverified.
