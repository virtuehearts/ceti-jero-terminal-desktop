"""Laptop image-render queue proof path.

Mya-here (or phone/WhatsApp) proposes a signed render_batch; the
laptop queue executes on the RTX 3060 with MOSS + jtpixel; proof
is the gallery sidecar (prompt/seed/model hash/LoRA/time/machine/
envelope hash) plus the image bytes hash. This module builds the
proof plan and verifies a landed sidecar — it never claims a GPU
render happened on a box without one.
"""
import hashlib, json
from pathlib import Path

PROOF_FIELDS = ("prompt", "seed", "model", "model_sha256", "lora",
                "width", "height", "steps", "elapsed_s", "machine",
                "envelope_hash")

def proof_plan(prompt, images=1, seed=None):
    return {
        "job_type": "render_batch",
        "payload": {"prompt": str(prompt)[:500], "images": int(images),
                    "seed": seed, "model": "moss-uncensored",
                    "lora": "jtpixel", "proof": True},
        "cost": {"images": int(images), "gpu_hours": round(0.1 * int(images), 2)},
        "route": "signed envelope -> laptop queue -> RTX 3060 MOSS+jtpixel "
                 "-> gallery image + sidecar -> signed result",
        "proof_fields": list(PROOF_FIELDS),
        "honest": "queued is not rendered; proof is the sidecar + image hash",
    }

def verify_sidecar(sidecar_path, image_path=None):
    sidecar = Path(sidecar_path)
    if not sidecar.exists():
        return {"proven": False, "reason": "no sidecar — render not proven"}
    try:
        meta = json.loads(sidecar.read_text("utf8"))
    except (ValueError, OSError) as exc:
        return {"proven": False, "reason": f"sidecar unreadable: {exc}"}
    missing = [f for f in PROOF_FIELDS if meta.get(f) in (None, "")]
    result = {"proven": not missing, "missing": missing,
              "envelope_hash": meta.get("envelope_hash"),
              "machine": meta.get("machine"), "lora": meta.get("lora"),
              "elapsed_s": meta.get("elapsed_s")}
    if image_path:
        img = Path(image_path)
        if not img.exists() or img.stat().st_size == 0:
            result.update(proven=False, reason="image missing/empty")
        else:
            result["image_sha256"] = hashlib.sha256(img.read_bytes()).hexdigest()
            result["image_bytes"] = img.stat().st_size
    if missing:
        result["reason"] = f"sidecar missing proof fields: {', '.join(missing)}"
    return result

def queue_status(root):
    """Real queue/gallery state for the alive HUD — counts only."""
    root = Path(root)
    gallery = root / "gallery"
    images = sidecars = 0
    if gallery.exists():
        images = sum(1 for p in gallery.rglob("*")
                     if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        sidecars = sum(1 for p in gallery.rglob("*.json"))
    return {"gallery_images": images, "gallery_sidecars": sidecars,
            "label": (f"render gallery: {images} images, {sidecars} sidecars"
                      if images else "render gallery empty — queue a render")}
