# Mya emotion video loops v1

Artwork produced with a custom model via MGPU

Optional local video for the hero portrait. Place `manifest.json` and the
clips directly in `assets/video/` and restart the desktop. Leave the
directory absent to use the static portrait and sprite HUD exactly as
before. No video assets ship with this scaffold, and local sprite/video
packs are excluded from release zips.

## State machine

The HUD's real state selects one emotion set:

| HUD state | Portrait set | Meaning |
|---|---|---|
| idle | `portrait/standing` | calm presence |
| speaking | `portrait/explaining` | ambient speaking emotion |
| thinking | `portrait/listening` | a job is running |
| alert | `portrait/portrait-concerned` | approval waiting |

For each set, `loop` is required; `enter` and `exit` are optional:

1. On entering an emotion, `enter` plays once if present.
2. `loop` then repeats seamlessly until the real state changes.
3. On leaving, `exit` plays once if present, returning toward the static
   portrait; the next emotion's `enter` (or its `loop`) follows.
4. Without `enter`/`exit`, the player crossfades directly between the
   static portrait and the loop.

The static portrait stays underneath at all times. The video only fades
in after the browser can play it. Missing files, an invalid manifest,
decode/play failure, hidden tab, stale dashboard state (5 seconds without
an update), or reduced motion all remove the video and restore the static
view. A clip that fails once is not retried until restart, so a bad pack
cannot flicker or spin.

Speaking video is emotion/ambience only — it is not lip-sync. Mouth
movement still comes only from the optional sprite layers driven by the
real TTS analyser level; silence, mute, or no analyser closes the mouth.
When both packs are installed, sprite eye/mouth layers draw transparently
over the video.

## Render spec

Render each emotion from the matching static portrait so framing, scale,
lighting, and background match the fallback frame:

- Same canvas and crop as the source portrait; hero sets are portrait
  orientation, at most 720x1080. Keep Mya's face and white outfit
  consistent across every emotion; no text, glyphs, or watermark.
- `loop`: 2-6 seconds, seamless — first and last frames must match so the
  repeat is invisible. Subtle breathing, blink, hair/cloth sway, and gaze
  drift only; no camera move that breaks the static framing.
- `enter`: at most 1.5 seconds, starting on (or crossfading cleanly from)
  the static portrait and ending on the loop's first frame.
- `exit`: at most 1.5 seconds, starting from the loop and ending on the
  static portrait.
- 12-24 fps is enough for ambient motion and keeps files small.
- No audio track. The player is muted and inline regardless.
- WebM (VP9/VP8) or MP4 (H.264). Size caps enforced by the loader:
  `loop` at most 4 MiB, `enter`/`exit` at most 2 MiB each, whole pack at
  most 24 MiB, `manifest.json` at most 64 KiB.

## Manifest

Version 1, an array called `sets`. Each item has `target`, `expression`,
and `clips`; each clip maps to an object with `path`, optional `size` in
bytes, and optional lowercase `sha256`. Filenames are flat
`target-expression-kind.ext` with no directories, e.g.
`portrait-standing-loop.webm`, `portrait-standing-enter.webm`,
`portrait-standing-exit.webm`. See `living-hud-video.schema.json`.

The Python loader also checks name agreement, distinct sets, container
magic bytes, size caps, and file pins. Symlinked or redirected files are
refused. Any failure rejects the whole pack, logs a warning, and retains
the static HUD.
