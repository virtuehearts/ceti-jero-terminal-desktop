# LoRAs shipped with the CETI Jero Terminal release

Mya runs inside the CETI Jero Terminal release, and the JT pixel
style LoRA ships with it for the MOSS uncensored stack — a bundled
release asset, not an afterthought.

- `manifest.json` is the source of truth: name, trigger (`jtpixel`),
  train base (MOSS-Image-Base), generate-on stack (MOSS-Image-SFT
  uncensored), file names, sha256/size, default weight, license.
- Status is **pending** until training outputs land
  (`jtpixel-style-F16.gguf`, `jtpixel-peft.safetensors`,
  `jtpixel-adapter-raw.safetensors`). Hash and size are filled from
  the real artifact — never fabricated.
- Render pipeline: Jero Terminal project renders load the jtpixel
  LoRA stacked with the uncensored stack by default, toggleable per
  job (`jtpixel: false`). Gallery JSON sidecars record LoRA
  name/hash/weight for every render that used it.
- Release packaging (`tools/package_release.py`) includes `loras/`,
  verifies the LoRA hash before packaging, and fails loud if the
  artifact is missing or mismatched. A release without the LoRA
  does not ship silently.

Artwork produced with a custom model via MGPU.
