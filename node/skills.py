"""Skills registry (0.6, expanded 0.9.6): Claude/OpenClaw compatible
+ custom creation.

A skill is skills/<name>/SKILL.md with YAML-style frontmatter
(name, description, version, triggers, permissions) plus optional
scripts/ references/ assets/ folders — the Claude skill layout.
OpenClaw workspace layouts (skills/<name>/SKILL.md inside a folder
or zip) import through the same path.

Safety, enforced here in code, never by the model:
- Import never executes code. Scripts are stored inert and run only
  through signed jobs under the approval tiers.
- Imports land disabled and unsigned-labelled, with provenance
  (source, sha256, origin format) recorded beside the skill.
  Jero approves before a skill is enabled.
- Declared permissions gate actions: an action outside the declared
  set is refused; publish/spend/destructive always need Jero,
  whatever a skill declares.
- Zip/folder imports are path-sandboxed: traversal, absolute paths,
  symlinks, oversized or over-count archives are refused.
- Skill text never carries secrets.
Custom skills: Mya drafts from a description, trial-runs dry
(validate + permission check, nothing executes), versions are
archived and rollback restores the prior version. Export produces a
Claude-compatible zip that re-imports cleanly.
"""
import hashlib, io, json, re, shutil, zipfile
from pathlib import Path
from . import envelope as env

NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,48}")
SECRET_RE = re.compile(
    r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S+"
    r"|bearer\s+[A-Za-z0-9._-]{12,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9_-]{16,}|\bghp_[A-Za-z0-9]{16,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{16,}", re.I)

# Declared permission vocabulary. Actions map to the permission they
# need; anything unmapped is refused (fail closed).
PERMISSIONS = {"read", "write", "network", "queue", "publish",
               "spend", "destructive"}
ACTION_PERMISSION = {
    "read_file": "read", "list": "read", "search": "read",
    "write_file": "write", "edit": "write",
    "fetch": "network", "browse": "network",
    "queue_job": "queue", "run_script": "queue",
    "publish": "publish", "post": "publish",
    "spend": "spend", "purchase": "spend",
    "delete": "destructive",
}
JERO_ONLY_PERMISSIONS = {"publish", "spend", "destructive"}

MAX_IMPORT_FILES = 200
MAX_IMPORT_BYTES = 20 * 1024 * 1024
SKILL_SUBDIRS = ("scripts", "references", "assets")


def _parse_list(value):
    value = value.strip().strip("[]")
    return [v.strip().strip("'\"") for v in value.split(",") if v.strip()]


def _parse(text):
    meta, body = {}, text
    if text.startswith("---"):
        head, _, body = text[3:].partition("---")
        for line in head.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if k in ("triggers", "permissions", "allowed-tools"):
                    meta[k] = _parse_list(v)
                else:
                    meta[k] = v.strip("'\"")
    return meta, body.strip()


def _permissions_of(meta):
    raw = meta.get("permissions") or []
    # Claude skills may declare allowed-tools instead; map the common
    # tool names onto our permission vocabulary, unknown tools drop.
    tool_map = {"read": "read", "grep": "read", "glob": "read",
                "write": "write", "edit": "write",
                "webfetch": "network", "websearch": "network",
                "bash": "queue", "task": "queue"}
    perms = {p.lower() for p in raw if p.lower() in PERMISSIONS}
    for tool in meta.get("allowed-tools") or []:
        mapped = tool_map.get(tool.lower().split("(")[0].strip())
        if mapped:
            perms.add(mapped)
    return sorted(perms)


def validate_skill(name, description, body, permissions=()):
    if not NAME_RE.fullmatch(name or ""):
        raise ValueError("skill name must be kebab-case")
    if not (description or "").strip():
        raise ValueError("skill needs a description")
    if SECRET_RE.search(body or "") or SECRET_RE.search(description or ""):
        raise ValueError("skills never carry secrets")
    bad = {p for p in permissions} - PERMISSIONS
    if bad:
        raise ValueError(f"unknown permissions: {sorted(bad)}")


def render_skill(name, description, body, version=1, triggers=(),
                 permissions=()):
    validate_skill(name, description, body, permissions)
    lines = ["---", f"name: {name}", f"description: {description}",
             f"version: {version}"]
    if triggers:
        lines.append("triggers: [" + ", ".join(triggers) + "]")
    if permissions:
        lines.append("permissions: [" + ", ".join(sorted(permissions)) + "]")
    lines += ["---", "", body.strip(), ""]
    return "\n".join(lines)


def _provenance_path(root, name):
    return Path(root) / name / "provenance.json"


def _read_provenance(root, name):
    path = _provenance_path(root, name)
    if path.exists():
        try:
            return json.loads(path.read_text("utf-8"))
        except ValueError:
            return {}
    return {}


def _write_provenance(root, name, record):
    path = _provenance_path(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, sort_keys=True), "utf-8")


def list_skills(root):
    root = Path(root); out = []
    if not root.exists(): return out
    for path in sorted(root.glob("*/SKILL.md")):
        raw = path.read_bytes()
        meta, body = _parse(raw.decode("utf-8").replace("\r\n", "\n"))
        name = meta.get("name", path.parent.name)
        prov = _read_provenance(root, path.parent.name)
        digest = hashlib.sha256(raw).hexdigest()
        # Tamper evidence (0.11.11): provenance records the SKILL.md
        # hash at import/approval. A later edit no longer rides the
        # old approval — the skill drops to disabled + unsigned
        # until Jero re-approves the new bytes. A recorded
        # signature must also verify over the recorded hash.
        baseline = prov.get("skill_md_sha256") \
            or prov.get("skill_sha256")
        tampered = bool(baseline and baseline != digest)
        signed = bool(prov.get("signature")) and not tampered
        if signed and prov.get("public_key") and baseline:
            from . import identity as _identity
            signed = _identity.verify(
                prov["public_key"], bytes.fromhex(baseline),
                prov["signature"])
            tampered = tampered or not signed
        enabled = bool(prov.get("enabled", True)) and not tampered
        out.append({
            "name": name,
            "description": meta.get("description", ""),
            "version": int(meta.get("version", 1)),
            "triggers": meta.get("triggers", []),
            "permissions": _permissions_of(meta),
            "path": str(path), "body": body,
            "sha256": digest,
            # Bundled skills ship enabled; imports wait for Jero.
            "enabled": enabled,
            "tampered": tampered,
            "source": prov.get("source", "bundled"),
            "origin": prov.get("origin", "bundled"),
            "signed": signed,
            "signer": prov.get("signer", "") if signed else "",
        })
    return out


def get_skill(root, name):
    for skill in list_skills(root):
        if skill["name"] == name:
            return skill
    raise ValueError(f"unknown skill {name}")


def check_permission(skill, action):
    """Gate an action on the skill's declared permissions. Returns
    the approval tier the action needs; raises if not declared.
    Publish/spend/destructive are Jero-tier whatever is declared."""
    needed = ACTION_PERMISSION.get(action)
    if needed is None:
        raise ValueError(f"unknown action {action}")
    if needed not in skill.get("permissions", []):
        raise ValueError(
            f"skill {skill.get('name')} does not declare {needed}")
    if not skill.get("enabled", True):
        raise ValueError(f"skill {skill.get('name')} is not enabled")
    return "jero" if needed in JERO_ONLY_PERMISSIONS else "auto"


def _archive_version(root, name):
    path = Path(root) / name / "SKILL.md"
    if not path.exists():
        return
    meta, _ = _parse(path.read_text("utf-8"))
    version = int(meta.get("version", 1))
    dest = Path(root) / ".versions" / name / f"v{version}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.write_bytes(path.read_bytes())


def write_skill(root, name, description, body, version=1, triggers=(),
                permissions=()):
    _archive_version(root, name)
    path = Path(root) / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_skill(name, description, body, version,
                                 triggers, permissions), "utf-8")
    return path


def _refresh_baseline(root, name):
    """After an in-app refine/rollback the new bytes are the
    reviewed state: move the tamper baseline, drop the old
    signature (it signed other bytes). Enabled state is kept —
    refinement is a Mya-tier signed job, unlike a silent edit."""
    record = _read_provenance(root, name)
    if not record:
        return
    path = Path(root) / name / "SKILL.md"
    record["skill_md_sha256"] = hashlib.sha256(
        path.read_bytes()).hexdigest()
    for key in ("signature", "signer", "public_key", "skill_sha256"):
        record.pop(key, None)
    _write_provenance(root, name, record)


def refine_skill(root, name, body):
    cur = get_skill(root, name)
    write_skill(root, name, cur["description"], body,
                version=cur["version"] + 1,
                triggers=cur["triggers"],
                permissions=cur["permissions"])
    _refresh_baseline(root, name)
    return get_skill(root, name)


def rollback_skill(root, name):
    """Restore the highest archived version below the current one."""
    cur = get_skill(root, name)
    folder = Path(root) / ".versions" / name
    versions = sorted(
        (int(p.stem[1:]), p) for p in folder.glob("v*.md")
        if p.stem[1:].isdigit() and int(p.stem[1:]) < cur["version"])
    if not versions:
        raise ValueError(f"no prior version of {name} to roll back to")
    _, prior = versions[-1]
    _archive_version(root, name)
    path = Path(root) / name / "SKILL.md"
    path.write_bytes(prior.read_bytes())
    _refresh_baseline(root, name)
    return get_skill(root, name)


def draft_from_description(name, description, triggers=(), permissions=()):
    """Mya drafts a custom skill body from a plain description.
    Deterministic template: triggers, steps, limits — Jero edits
    and approves before it enables."""
    validate_skill(name, description, "", permissions)
    trigger_lines = "\n".join(f"- {t}" for t in triggers) or \
        f"- When Jero asks for: {description}"
    perm_lines = ", ".join(sorted(permissions)) or "read only"
    body = f"""# {name}

{description}

## Triggers
{trigger_lines}

## Steps
1. Read the relevant real state first; unknown stays unknown.
2. Plan the smallest complete pass and queue it as a signed job.
3. Verify the result and report with receipts.

## Limits
- Declared permissions: {perm_lines}. Anything outside them is refused.
- Publish, spend and destructive steps always need Jero's tap.
- Nothing simulated; honest numbers, scored is not passed."""
    return body


def create_skill(root, name, description, body=None, triggers=(),
                 permissions=(), identity=None):
    """Create a custom skill, disabled until Jero's first approval."""
    if (Path(root) / name / "SKILL.md").exists():
        raise ValueError(f"skill {name} already exists")
    body = body or draft_from_description(name, description, triggers,
                                          permissions)
    write_skill(root, name, description, body, 1, triggers, permissions)
    record = {"source": "custom", "origin": "created in app",
              "enabled": False, "approved_by": "",
              "skill_md_sha256": hashlib.sha256(
                  (Path(root) / name / "SKILL.md")
                  .read_bytes()).hexdigest()}
    if identity is not None:
        skill = get_skill(root, name)
        record.update(sign_skill(identity, skill))
    _write_provenance(root, name, record)
    return get_skill(root, name)


def approve_skill(root, name, approver="jero", identity=None, *, expected_digest=None):
    """Jero's first approval enables an imported/custom skill."""
    if approver != "jero":
        raise ValueError("only Jero approves a skill for enable")
    skill = get_skill(root, name)
    record = _read_provenance(root, name)
    if expected_digest is not None and skill["sha256"] != expected_digest:
        raise ValueError("Skill changed since review")
    # Approval binds to the exact bytes Jero reviewed.
    record.update({"enabled": True, "approved_by": approver,
                   "skill_md_sha256": skill["sha256"]})
    if identity is not None:
        record.update(sign_skill(identity, skill))
    else:
        # A signature over older bytes must not poison (or bless)
        # the newly approved bytes.
        for key in ("signature", "signer", "public_key",
                    "skill_sha256"):
            record.pop(key, None)
    _write_provenance(root, name, record)
    return get_skill(root, name)


def trial_run(root, name, actions=()):
    """Dry trial: validate + permission-check planned actions.
    Nothing executes, nothing is queued."""
    skill = get_skill(root, name)
    if skill.get("tampered"):
        # Grok P1: edited bytes never ride the old approval, not
        # even for a dry trial. Jero re-approves reviewed bytes
        # through approve_skill, or the skill stays disabled.
        raise ValueError(
            f"skill {name} is tampered (hash mismatch) — disabled; "
            "trial and enable refused until Jero re-approves the "
            "reviewed bytes")
    validate_skill(skill["name"], skill["description"], skill["body"],
                   skill["permissions"])
    plan = []
    for action in actions:
        try:
            tier = check_permission({**skill, "enabled": True}, action)
            plan.append({"action": action, "allowed": True, "tier": tier})
        except ValueError as exc:
            plan.append({"action": action, "allowed": False,
                         "reason": str(exc)})
    return {"skill": name, "version": skill["version"], "dry_run": True,
            "enabled": skill["enabled"], "plan": plan,
            "steps_preview": [ln for ln in skill["body"].splitlines()
                              if ln.strip()][:12]}


def _safe_relpath(raw):
    # Reject traversal, absolute (POSIX + Windows drive/UNC), NUL,
    # drive-relative "C:foo", and Windows trailing dot/space or
    # reserved device names (Grok review hardening).
    if not isinstance(raw, str) or "\x00" in raw:
        raise ValueError(f"unsafe path in import: {raw!r}")
    norm = raw.replace("\\", "/")
    if norm.startswith("/") or (len(norm) > 1 and norm[1] == ":"):
        raise ValueError(f"unsafe path in import: {raw}")
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    reserved = {"con", "prn", "aux", "nul"} | \
        {f"com{i}" for i in range(1, 10)} | \
        {f"lpt{i}" for i in range(1, 10)}
    for p in parts:
        if p == ".." or ":" in p or p != p.rstrip(". ") \
                or p.split(".")[0].lower() in reserved:
            raise ValueError(f"unsafe path in import: {raw}")
    if not parts:
        raise ValueError(f"unsafe path in import: {raw}")
    return parts


def _collect_import(source):
    """Return ({relpath: bytes}, origin_format). Folder or zip;
    Claude layout (<name>/SKILL.md or SKILL.md at root) and OpenClaw
    workspace layout (skills/<name>/SKILL.md) both resolve."""
    source = Path(source)
    files = {}
    seen = set()

    def _add(rel, data):
        # Duplicate entries (exact or case-folded, which collide
        # on Windows/macOS filesystems) are refused: the second
        # copy must never silently replace the reviewed first.
        if rel.lower() in seen:
            raise ValueError(f"duplicate path in import: {rel}")
        seen.add(rel.lower())
        files[rel] = data

    if source.is_dir():
        paths = [p for p in sorted(source.rglob("*")) if p.is_file()
                 or p.is_symlink()]
        if len(paths) > MAX_IMPORT_FILES:
            raise ValueError("skill import has too many files")
        total = 0
        for path in paths:
            if path.is_symlink():
                raise ValueError("symlinks are refused in skill imports")
            total += path.stat().st_size
            if total > MAX_IMPORT_BYTES:
                raise ValueError("skill import is too large")
            rel = "/".join(_safe_relpath(
                str(path.relative_to(source))))
            _add(rel, path.read_bytes())
        origin = "folder"
    elif source.suffix.lower() == ".zip" and source.is_file():
        with zipfile.ZipFile(source) as archive:
            infos = [i for i in archive.infolist() if not i.is_dir()]
            if len(infos) > MAX_IMPORT_FILES:
                raise ValueError("skill import has too many files")
            # Declared sizes gate decompression: a zip bomb is
            # refused before any entry is inflated (0.11.11).
            if sum(i.file_size for i in infos) > MAX_IMPORT_BYTES:
                raise ValueError("skill import is too large")
            for info in infos:
                if info.external_attr >> 16 & 0o170000 == 0o120000:
                    raise ValueError(
                        "symlinks are refused in skill imports")
                rel = "/".join(_safe_relpath(info.filename))
                _add(rel, archive.read(info))
        origin = "zip"
    else:
        raise ValueError("import source must be a folder or .zip")
    if sum(len(b) for b in files.values()) > MAX_IMPORT_BYTES:
        raise ValueError("skill import is too large")
    # Locate SKILL.md: root, <name>/, or skills/<name>/ (OpenClaw).
    candidates = [r for r in files if r == "SKILL.md"
                  or r.endswith("/SKILL.md")]
    if not candidates:
        raise ValueError("no SKILL.md found in import")
    skill_md = min(candidates, key=lambda r: (r.count("/"), r))
    prefix = skill_md[:-len("SKILL.md")]
    if prefix.startswith("skills/") and prefix.count("/") == 2:
        origin += "+openclaw"
    elif prefix:
        origin += "+claude"
    scoped = {r[len(prefix):]: b for r, b in files.items()
              if r.startswith(prefix) and r != prefix}
    return scoped, origin


def import_skill(root, source, identity=None):
    """Import a Claude/OpenClaw skill from folder or zip. Stored
    inert and disabled, provenance recorded, nothing executed."""
    files, origin = _collect_import(source)
    text = files["SKILL.md"].decode("utf-8")
    meta, body = _parse(text)
    name = meta.get("name", "")
    permissions = _permissions_of(meta)
    validate_skill(name, meta.get("description", ""), body, permissions)
    dest = Path(root) / name
    if (dest / "SKILL.md").exists():
        raise ValueError(f"skill {name} already exists")
    digest = hashlib.sha256()
    for rel in sorted(files):
        _safe_relpath(rel)
        digest.update(rel.encode()); digest.update(files[rel])
    for rel, data in files.items():
        parts = _safe_relpath(rel)
        if len(parts) > 1 and parts[0] not in SKILL_SUBDIRS:
            continue  # only scripts/references/assets ride along
        if len(parts) == 1 and rel != "SKILL.md":
            continue  # stray top-level files never ride along
        target = dest.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o644)  # scripts stored inert, never executable
    record = {"source": str(source), "origin": origin,
              "sha256": digest.hexdigest(), "enabled": False,
              "skill_md_sha256": hashlib.sha256(
                  files["SKILL.md"]).hexdigest(),
              "approved_by": "", "unsigned_import": True}
    _write_provenance(root, name, record)
    return get_skill(root, name)


def export_skill(root, name, dest_zip):
    """Export a Claude-compatible zip: <name>/SKILL.md plus any
    scripts/references/assets. Re-imports through import_skill."""
    skill = get_skill(root, name)
    folder = Path(root) / name
    dest_zip = Path(dest_zip)
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{name}/SKILL.md",
                         (folder / "SKILL.md").read_bytes())
        for sub in SKILL_SUBDIRS:
            base = folder / sub
            if base.exists():
                for path in sorted(base.rglob("*")):
                    if path.is_file() and not path.is_symlink():
                        archive.write(path, f"{name}/{sub}/"
                                      + str(path.relative_to(base)))
    return {"path": str(dest_zip), "skill": name,
            "sha256": hashlib.sha256(dest_zip.read_bytes()).hexdigest()}


def sign_skill(identity, skill):
    digest = skill["sha256"]
    return {"skill": skill["name"], "version": skill["version"],
            "sha256": digest, "skill_sha256": digest,
            "skill_md_sha256": digest,
            "signer": identity.node_id,
            "public_key": identity.public_key.hex(),
            "signature": identity.sign(bytes.fromhex(digest))}


def propose_skill_job(identity, name, description, body, is_new=True,
                      existing_skill_sha256=None):
    render_skill(name, description, body)  # validate before signing
    payload = {
        "skill": name, "description": description,
        "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "new_skill": bool(is_new),
        "approval": "jero first approval" if is_new else "mya refinement"}
    if not is_new and existing_skill_sha256:
        # Refinement tier requires the existing skill's hash pinned
        # in the signed payload; without it policy treats the job
        # as a new skill (Jero first approval).
        payload["existing_skill_sha256"] = existing_skill_sha256
    return env.make_envelope(identity, "skill_write", payload)

# --- Skills hub (0.11): local index + import review queue ----------
# No remote hub fetch: the index is built from local skills plus
# staged imports awaiting Jero review. Importing from the hub queue
# still lands disabled/inert through import_skill above.

def hub_index(root):
    """Local skills index: name/description/permissions/state only."""
    return [{"name": s["name"], "description": s["description"],
             "version": s["version"], "permissions": s["permissions"],
             "triggers": s["triggers"], "enabled": s["enabled"],
             "source": s["source"], "signed": s["signed"]}
            for s in list_skills(root)]

def hub_queue(root):
    """Imports awaiting Jero review (disabled, unsigned-labelled)."""
    return [s for s in hub_index(root)
            if not s["enabled"] and s["source"] != "bundled"]

def hub_search(root, query):
    q = (query or "").lower()
    return [s for s in hub_index(root)
            if q in s["name"].lower()
            or q in s["description"].lower()
            or any(q in t.lower() for t in s["triggers"])]
