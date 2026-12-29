# Integrated UI/art inventory (0.7)

Mined from Jero Terminal: The Source (darknet.ca labs) sources on
this box. Selected assets only (~153 KB total). Artwork produced
with a custom model via MGPU.

## Integrated
- Transparent Mya expression heads `assets/heads/mya-*.webp`
  (neutral/listening/speaking/curious/worried/pleased, 256px,
  from `jero-terminal-renpy/game/images/heads22/mya/`): presence
  state swaps in command center, panel motif.
- Feathered alpha cutouts `assets/mya-head.png`,
  `assets/mya-head-profile.png` (from World/assets/mya.webp and
  mya-mirror.webp): layered hologram heads over scene art.
- UI icons `assets/icons/*.webp` (signature_key, memory_bank,
  modem_dial, cassette_archive, bbs_inbox, diagnostic_trace;
  from `game/images/ui/v51/`): panel/music iconography.
- CRT scanline overlay + JT-98 console language (from
  `ceti-pages/terminals/sun.html`): hero/panels.
- CETI sound engine (PlantLab detuned synth, engine v2) vendored
  as `music/engine.js` (see music/tracks.json credits).

- Full Mya portraits `assets/portrait/*.webp` (0.8, ~275 KB:
  standing/explaining/listening/technician from
  `char33/mya/`, terminal avatar, portrait_concerned from
  `mya/`; resized 450x720/416px): command-center central
  presence + persistent rail, state swaps.

## Left behind (reasons)
- Full Ren'Py art tree (~987 MB incl. masters/staging): bloat;
  selected heads/icons only, rest stays in the game repo.
- Blink frames `store/v46-promo/.../mya_frames/*.png` (1254px,
  ~2.6 MB each, opaque): expression heads cover aliveness at
  1/100th size; no fake lip-sync.
- ui-suite simulations/quizzes/minigames HTML: game fiction
  surfaces, not desktop-system function; style language borrowed,
  code not copied (nothing simulated rule).
- terminals/*.html full pages: JT-98 already in app; scanline/
  bezel language adopted, pages not embedded.
- Soundfont binaries (GeneralUser GS 32 MB, GMGSx 4 MB): WebAudio
  engine needs none; game FluidSynth path credits in manifest.

- 0.11.48: all Mya heads/portraits/avatar/cutouts regenerated
  to Jero new spec (pigtails, tiara, crop tee, yoga pants,
  light warm tan); spec master `assets/portrait/mya-spec-master.webp`;
  8 animation loops rebuilt, manifest re-pinned. Artwork
  produced with a custom model via MGPU.
