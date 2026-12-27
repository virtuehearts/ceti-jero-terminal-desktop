"""Image gallery with JSON prompt sidecars.

Every generated image gets a sidecar: same basename, .json extension,
recording exactly what made it — prompt, negative prompt, seed, model
bundle + hash, sampler settings, timestamps, machine/node id, and the
job envelope hash when it came through the node layer. Images without
a sidecar are legacy/unknown; metadata is never fabricated for them.

The generated gallery page is read-only and filterable, in JT-98
console style. The desktop app writes the same sidecar in render().
"""

import hashlib
import html
import shutil
import json
import time
from pathlib import Path

from . import console

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
SIDECAR_SCHEMA = "ceti-image-sidecar/1"


def write_sidecar(image_path, prompt, seed, model, model_sha256="",
                  negative_prompt="", size="", cfg=None, steps=None,
                  machine="", envelope_hash="", loras=None, extra=None, now=None):
    image_path = Path(image_path)
    sidecar = {
        "schema": SIDECAR_SCHEMA,
        "image": image_path.name,
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "seed": seed,
        "model": model,
        "model_sha256": model_sha256,
        "sampler": {"size": size, "cfg": cfg, "steps": steps},
        "created_at": int(time.time() if now is None else now),
        "machine": machine,
        "envelope_hash": envelope_hash,
        "loras": loras or [],
    }
    if extra:
        sidecar["extra"] = extra
    path = image_path.with_suffix(".json")
    path.write_text(json.dumps(sidecar, indent=2, sort_keys=True) + "\n", "utf-8")
    return path


def read_sidecar(image_path):
    path = Path(image_path).with_suffix(".json")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (ValueError, OSError):
        return None
    return data if data.get("schema") == SIDECAR_SCHEMA else None


def scan(directory):
    """Return gallery entries: image path + sidecar or legacy marker."""
    directory = Path(directory)
    entries = []
    if not directory.exists():
        return entries
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() in IMAGE_SUFFIXES:
            sidecar = read_sidecar(path)
            entries.append({
                "image": path,
                "sidecar": sidecar,
                "legacy": sidecar is None,
            })
    return entries


def _esc(value):
    return html.escape(str(value), quote=True)


def render_gallery(entries, title="Image gallery", state=None):
    cards = []
    for entry in entries:
        name = entry["image"].name
        if entry["legacy"]:
            meta = '<p class="dim">legacy image — no sidecar, prompt unknown</p>'
            search = name.lower() + " legacy"
        else:
            s = entry["sidecar"]
            sampler = s.get("sampler") or {}
            meta = (
                f"<p>{_esc(s.get('prompt', ''))}</p>"
                f'<p class="dim">seed {_esc(s.get("seed", "?"))} · '
                f"{_esc(s.get('model', ''))} · {_esc(sampler.get('size', ''))} · "
                f"CFG {_esc(sampler.get('cfg', '?'))} · "
                f"{_esc(sampler.get('steps', '?'))} steps</p>"
                f"<details><summary>JSON</summary><pre>"
                f"{_esc(json.dumps(s, indent=2, sort_keys=True))}</pre></details>"
            )
            search = (name + " " + str(s.get("prompt", "")) + " " +
                      str(s.get("model", ""))).lower()
        cards.append(
            f'<figure class="card" data-search="{_esc(search)}">'
            f'<img src="{_esc(name)}" alt="{_esc(name)}">'
            f"<figcaption><strong>{_esc(name)}</strong>{meta}</figcaption></figure>")
    sidecars = sum(1 for e in entries if not e["legacy"])
    body = f"""
<div class="panel"><h2>GALLERY // JSON PROMPTS</h2>
<p class="dim">Every image shows what made it. Legacy images have no
sidecar; their prompt is unknown, never invented.</p>
<p><input class="filter" id="filter" type="search"
placeholder="filter by prompt, model, name..."></p>
<div class="grid">{''.join(cards) or '<p class="dim">no images yet</p>'}</div>
</div>
<script>
document.getElementById('filter').addEventListener('input', function (e) {{
  var q = e.target.value.toLowerCase();
  document.querySelectorAll('.card').forEach(function (card) {{
    card.style.display = card.dataset.search.includes(q) ? '' : 'none';
  }});
}});
</script>
"""
    state = dict(state or {})
    state.setdefault("display_name", "Gallery")
    state["gallery_images"] = len(entries)
    state["gallery_sidecars"] = sidecars
    return console.page(title, "GALLERY // TERMINAL READY", state,
                        body_html=body)


def generate(directory, out_name="gallery.html", title="Image gallery"):
    directory = Path(directory)
    entries = scan(directory)
    out = directory / out_name
    out.write_text(render_gallery(entries, title=title), "utf-8")
    return out, entries

def curate(image_path, action):
    """Keep/archive curation (improvement 3). Archive moves the
    sidecar under archive/ and records its hash; never deletes.
    Caller wraps this in a signed mya-tier job."""
    image_path = Path(image_path)
    sidecar = image_path.with_suffix(".json")
    if action == "keep":
        return {"action": "keep", "image": image_path.name, "moved": False}
    if action != "archive":
        raise ValueError(f"unknown curation action {action!r}")
    if not sidecar.exists():
        raise ValueError("no sidecar to archive")
    digest = hashlib.sha256(sidecar.read_bytes()).hexdigest()
    dest_dir = image_path.parent / "archive"
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / sidecar.name
    if dest.exists():
        raise ValueError("archive already has this sidecar")
    shutil.move(str(sidecar), str(dest))
    return {"action": "archive", "image": image_path.name,
            "sidecar_sha256": digest, "moved_to": str(dest)}
