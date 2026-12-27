# LoRAs shipped with the CETI Jero Terminal release

Mya runs inside the CETI Jero Terminal release, and the JT pixel
style LoRA ships with it for the MOSS uncensored stack — a bundled
release asset, not an afterthought.

- `manifest.json` is the source of truth: name, trigger (`jtpixel`),
  train base (MOSS-Image-Base), generate-on stack (MOSS-Image-SFT
  uncensored), file names, sha256/size, default weight, license.
- Status is **ready** (trained 2026-12-27, Kaggle v5, 2000 steps,
  final loss 0.7198; no eval grids were produced, so laptop render
  proof is still owed). `jtpixel-style-F16.gguf` is 148,711,360
  bytes, sha256
  `cb0f41d62b0e801311f45e11f6b0c8a5634e7758add5102118253911658ebb3b`.
  The binary is not committed to git (>100MB): fetch it from the
  private Drive link in `manifest.json`, then install with
  `python tools/fetch_lora.py --from-file <downloaded.gguf>` —
  size and sha256 must match the manifest or nothing installs.
  The loader refuses hash-mismatched files.
- Render pipeline: Jero Terminal project renders load the jtpixel
  LoRA stacked with the uncensored stack by default, toggleable per
  job (`jtpixel: false`). Gallery JSON sidecars record LoRA
  name/hash/weight for every render that used it.
- Release packaging (`tools/package_release.py`) includes `loras/`,
  verifies the LoRA hash before packaging, and fails loud if the
  artifact is missing or mismatched. A release without the LoRA
  does not ship silently.

Artwork produced with a custom model via MGPU.
