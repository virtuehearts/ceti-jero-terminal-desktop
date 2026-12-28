# Mya HUD art pack v1

Artwork produced with a custom model via MGPU

Place manifest.json and the transparent PNG or WebP layers directly in
assets/sprites/ and restart the desktop. Leave the directory absent to use
the original HUD. See living-hud.schema.json. Each set targets one original
image, e.g. target heads and expression neutral for assets/heads/mya-neutral.webp.
Use the suffix after mya- for portraits too. The schema lists supported names.
The current HUD selects neutral/standing, curious/listening, worried/portrait-concerned
and speaking/explaining. Other sets are reserved until the HUD selects those bases.

Use the source image's native width and height as the master canvas. Export
cropped layers at 1:1, up to 512 by 512 pixels and 64 KiB each, with identical
crop boxes per feature. Center eyes, brow and hair crops on the midpoint of
the eyes and mouth crops on the lip center. Divide each center's x and y by
master width and height respectively, measured from top left. Record those
pairs in anchors.eyes and anchors.mouth. Paint over the original feature
inside each crop and leave surrounding pixels transparent. Use still frames.

Use version 1 and an array called sets. Each item has target, expression,
anchors and layers. In layers map each required name below to an object
with path, optional size in bytes and optional lowercase sha256. For example
the eyes-half path for the neutral head is heads-neutral-eyes-half.webp.
Use target-expression-layer.ext, without directories. Include eyes-open,
eyes-half, eyes-closed, mouth-closed, mouth-small, mouth-open, mouth-wide.
Optional brow and hair draw last. Limit manifest.json to 64 KiB. The Python
loader also checks name agreement, distinct sets and file pins. Invalid packs
log a warning and retain the original HUD. Browser decode failures disable
the affected set and log to the console.

Blink uses the existing 130 ms timer with transitions at 30 and 100 ms.
Mouth opens at playback peaks 0.06, 0.18 and 0.38 and steps down below each
threshold minus 0.02. Silence, mute or unavailable audio closes it. Hidden,
reduced motion or stale state (including 5 seconds without a dashboard update)
restores the original image. No sprite assets ship with this scaffold.

Measured anchors (Neon, 2026-12-28): all 8 selected sets were measured
on native pixel grids — heads neutral/curious/worried/speaking (256x256)
and portrait standing/listening/explaining (450x720) plus
portrait-concerned (416x416). Each base has its own face position; do
not reuse crops across bases. Values and 1:1 crop boxes live in
living-hud-anchors.json; living-hud-manifest-template.json carries the
same anchors with layer paths only (no hashes until layers exist).
Alignment is UNVERIFIED until the loader test runs on painted layers.

tools/sprite_pack.py closes the loop: `crop` cuts the 16 reference
boxes from the local masters (refusing if a master size differs from
the measured canvas), `validate manifest.json` checks schema/loader
rules plus size/sha256 pins, and `pin manifest.json` fills exact size
and lowercase sha256 from the real layer files. Paint from the lossless
masters on disk, never from re-encoded copies.

Emotion video loops (enter/loop/exit over the static portrait) are
specified in LIVING-HUD-VIDEO.md; sprite eye/mouth layers draw
over the video when both packs are installed.
