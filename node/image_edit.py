"""Image editing (0.6): MOSS img2img / inpaint / upscale / bg-swap.

Edit jobs ride the same queue + gallery sidecar system as renders.
Sidecars record source image + hash, ops, LoRA stack (jtpixel +
uncensored by default for Jero Terminal work). 6GB presets keep the
RTX 3060 Laptop inside budget; live generation is a laptop proof.
"""
import hashlib, json, time
from pathlib import Path
from . import gallery

OPS = ("img2img", "inpaint", "upscale", "bg_swap")
PRESETS_6GB = {
    "balanced": {"size": "512x512", "cfg": 3, "steps": 30,
                 "tiled_vae": True, "vram_target_gib": 5.5},
    "eco": {"size": "512x512", "cfg": 3, "steps": 24,
            "tiled_vae": True, "vram_target_gib": 4.25},
    "upscale": {"scale": 2, "tile": 256, "vram_target_gib": 5.0},
}
DEFAULT_LORAS = [{"name": "jtpixel", "weight": 0.8},
                 {"name": "moss-uncensored", "weight": 1.0}]

def validate_job(job):
    op = job.get("op")
    if op not in OPS: raise ValueError(f"unknown edit op {op}")
    if not job.get("source"): raise ValueError("edit job needs source image")
    if op in ("inpaint", "bg_swap") and not job.get("mask"):
        raise ValueError(f"{op} needs a mask")
    if op == "img2img" and not job.get("prompt"):
        raise ValueError("img2img needs a prompt")
    strength = float(job.get("strength", 0.6))
    if not 0 < strength <= 1: raise ValueError("strength must be in (0,1]")
    return True

def build_args(job, exe="sd-cli"):
    """sd-cli argument list; execution happens on the laptop GPU."""
    validate_job(job)
    preset = PRESETS_6GB[job.get("preset", "balanced")]
    args = [exe, "--init-img", job["source"]]
    if job.get("mask"): args += ["--mask", job["mask"]]
    if job.get("prompt"): args += ["-p", job["prompt"]]
    if job.get("negative"): args += ["-n", job["negative"]]
    args += ["--strength", str(job.get("strength", 0.6)),
             "--steps", str(job.get("steps", preset.get("steps", 30))),
             "--cfg-scale", str(job.get("cfg", preset.get("cfg", 3)))]
    if preset.get("tiled_vae"): args.append("--vae-tiling")
    for lora in job.get("loras", DEFAULT_LORAS):
        args += ["--lora-model-dir", "loras",
                 "--prompt-append", f"<lora:{lora['name']}:{lora['weight']}>"]
    if job["op"] == "upscale":
        args += ["--upscale-repeats", "1",
                 "--upscale-model", "models/upscale.gguf"]
    args += ["-o", job.get("output", "edit-output.png")]
    return args

def write_edit_sidecar(output, job, seed=0, machine="", envelope_hash="",
                       now=None):
    source = Path(job["source"])
    source_hash = (hashlib.sha256(source.read_bytes()).hexdigest()
                   if source.exists() else "")
    return gallery.write_sidecar(
        output, prompt=job.get("prompt", ""), seed=seed,
        model="moss-image-uncensored", negative_prompt=job.get("negative", ""),
        size=PRESETS_6GB[job.get("preset", "balanced")].get("size", ""),
        cfg=job.get("cfg", 3), steps=job.get("steps", 30), machine=machine,
        envelope_hash=envelope_hash, loras=job.get("loras", DEFAULT_LORAS),
        extra={"edit": {"op": job["op"], "source": source.name,
                        "source_sha256": source_hash,
                        "mask": Path(job["mask"]).name if job.get("mask") else "",
                        "strength": job.get("strength", 0.6),
                        "preset": job.get("preset", "balanced")}},
        now=now)
