"""Skills registry (0.6): Mya loads, writes and refines her own skills.

skills/<name>/SKILL.md with frontmatter (name, description, version).
Skills are versioned and signed with the node identity; a brand-new
skill is a signed job needing Jero's first approval, refinements of an
approved skill are Mya-tier. Skill text never carries secrets.
"""
import hashlib, re
from pathlib import Path
from . import envelope as env

def _parse(text):
    meta, body = {}, text
    if text.startswith("---"):
        head, _, body = text[3:].partition("---")
        for line in head.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1); meta[k.strip()] = v.strip()
    return meta, body.strip()

def list_skills(root):
    root = Path(root); out = []
    if not root.exists(): return out
    for path in sorted(root.glob("*/SKILL.md")):
        meta, body = _parse(path.read_text("utf-8"))
        out.append({"name": meta.get("name", path.parent.name),
                    "description": meta.get("description", ""),
                    "version": int(meta.get("version", 1)),
                    "path": str(path), "body": body,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return out

def render_skill(name, description, body, version=1):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,48}", name):
        raise ValueError("skill name must be kebab-case")
    if re.search(r"(api[_-]?key|token|password)\s*[:=]\s*\S+", body, re.I):
        raise ValueError("skills never carry secrets")
    return (f"---\nname: {name}\ndescription: {description}\n"
            f"version: {version}\n---\n\n{body.strip()}\n")

def write_skill(root, name, description, body, version=1):
    path = Path(root) / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_skill(name, description, body, version), "utf-8")
    return path

def refine_skill(root, name, body):
    existing = {s["name"]: s for s in list_skills(root)}
    if name not in existing: raise ValueError(f"unknown skill {name}")
    cur = existing[name]
    return write_skill(root, name, cur["description"], body,
                       version=cur["version"] + 1)

def sign_skill(identity, skill):
    digest = skill["sha256"]
    return {"skill": skill["name"], "version": skill["version"],
            "sha256": digest, "signer": identity.node_id,
            "signature": identity.sign(bytes.fromhex(digest))}

def propose_skill_job(identity, name, description, body, is_new=True):
    render_skill(name, description, body)  # validate before signing
    return env.make_envelope(identity, "skill_write", {
        "skill": name, "description": description,
        "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "new_skill": bool(is_new),
        "approval": "jero first approval" if is_new else "mya refinement"})
