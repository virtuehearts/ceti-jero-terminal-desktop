"""Safe tool registry (0.11): allowlisted, scoped, tiered.

Every tool names its approval tier and scope in code. Read tools are
auto within approved roots; writes/dev/test/router sends are mya;
publish/spend/destructive tools do not exist here at all — those stay
signed job types under owner-only policy, never direct tool calls.
"""
import json, re
from pathlib import Path
from . import devmode, isolation

TOOLS = {
    "files_read": {"tier": "auto", "scope": "approved roots, text only"},
    "files_write": {"tier": "mya", "scope": "approved roots, no .git/creds"},
    "git_branch": {"tier": "mya", "scope": "mya/* branches, never push"},
    "test_runner": {"tier": "mya", "scope": "allowlisted checks, isolated first"},
    "gallery_list": {"tier": "auto", "scope": "gallery sidecars read-only"},
    "music_track": {"tier": "auto", "scope": "local synth preset/track list"},
    "schedule_list": {"tier": "auto", "scope": "read schedules"},
    "schedule_create": {"tier": "mya", "scope": "signed schedule proposal"},
    "router_send": {"tier": "mya", "scope": "sealed relay envelope, allowlisted peer"},
    "memory_search": {"tier": "auto", "scope": "hybrid vector+FTS5 daily/curated/sessions, mode labelled"},
    "vector_memory_index": {"tier": "mya", "scope": "signed local EmbeddingGemma index; external embed Jero"},
    "render_proof": {"tier": "auto<=32", "scope": "signed render_batch + sidecar proof verify"},
    "vault_request": {"tier": "mya", "scope": "provider allowlist; key stays in vault"},
    "render": {"tier": "auto<=32, mya<=128", "scope": "signed render job"},
    "research": {"tier": "auto<=60min", "scope": "signed research job"},
    "cloud_inference": {"tier": "free auto<=20k, mya<=200k", "scope": "explicit provider+model via vault"},
    "kaggle": {"tier": "mya<=4 GPU-h", "scope": "signed Kaggle job"},
    "background_queue": {"tier": "mya", "scope": "loop/scheduler/workspace queue, signed jobs"},
    "web_research": {"tier": "mya<=120min, jero login/download", "scope": "public https/YouTube, untrusted-tagged, VM guest owed"},
    "ffmpeg_media": {"tier": "mya, jero overwrite", "scope": "allowlisted ffmpeg ops, scoped roots, no raw filters"},
    "html_edit_preview": {"tier": "mya, jero publish", "scope": "scoped HTML edit, backup, preview/screenshot"},
    "image_edit": {"tier": "mya", "scope": "signed MOSS image edit job"},
}
FORBIDDEN = {"publish", "spend", "destructive", "shell", "eval"}

def tool_tier(name):
    if name in FORBIDDEN:
        raise ValueError(f"tool {name} does not exist by design")
    if name not in TOOLS: raise ValueError(f"unknown tool {name}")
    return TOOLS[name]["tier"]

_SENSITIVE_PARTS = {".git", ".ssh", ".gnupg", ".aws", "node-state",
                    "whatsapp-session"}
_SENSITIVE_NAME = re.compile(
    r"(?i)^(\.env(\..*)?|identity\.dat|id_(rsa|ed25519|ecdsa)(\.pub)?|"
    r".*\.(pem|key|p12|pfx|keystore)|credentials?(\..*)?|"
    r".*(secret|password|passwd|private[_-]?key|api[_-]?key|access[_-]?token).*)$")


def sensitive_path_refused(path):
    """True for credential/session/state paths (Neon P0: a model-planned
    files_read must never journal secrets from plaintext state)."""
    target = Path(str(path))
    return bool(_SENSITIVE_PARTS & set(target.parts)
                or _SENSITIVE_NAME.match(target.name))


def _scoped(path, approved_roots):
    target = Path(path).resolve()
    roots = [Path(r).resolve() for r in approved_roots]
    if not any(target == r or r in target.parents for r in roots):
        raise ValueError("path outside approved roots")
    if sensitive_path_refused(target):
        raise ValueError("protected path refused")
    return target

def files_read(path, approved_roots, max_chars=20000):
    target = _scoped(path, approved_roots)
    return {"path": str(target),
            "text": target.read_text("utf8", "replace")[:max_chars]}

def files_write(path, content, approved_roots):
    target = _scoped(path, approved_roots)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, "utf8")
    return {"path": str(target), "bytes": len(content.encode())}

def git_branch(repo, branch):
    if branch in devmode.PROTECTED_BRANCHES or \
            not re.fullmatch(r"mya/[A-Za-z0-9._-]+", branch or ""):
        raise ValueError("branches are mya/* only; merge/push is Jero")
    return {"repo": str(repo), "branch": branch, "pushed": False,
            "note": "branch prepared by dev commit flow; no push tool"}

def test_runner(repo, approved_roots, check="compile", **kw):
    return isolation.run_check(repo, approved_roots, check, **kw)

def gallery_list(root):
    root = Path(root); out = []
    if root.exists():
        for sidecar in sorted(root.rglob("*.json"))[:200]:
            try: meta = json.loads(sidecar.read_text("utf8"))
            except (ValueError, OSError): continue
            if isinstance(meta, dict) and ("prompt" in meta or
                                           "envelope_hash" in meta):
                out.append({"sidecar": str(sidecar.relative_to(root)),
                            "prompt": str(meta.get("prompt", ""))[:120],
                            "envelope_hash": meta.get("envelope_hash", "")})
    return {"items": out, "count": len(out)}

def audit():
    """Tool-breadth audit (0.11.7): every tool tiered/scoped, the
    refusal list absent by construction. Returns a plain report;
    raises if a forbidden tool ever appears in the registry."""
    overlap = FORBIDDEN & set(TOOLS)
    if overlap:
        raise ValueError(f"forbidden tools registered: {sorted(overlap)}")
    rows = [{"tool": name, "tier": spec["tier"], "scope": spec["scope"]}
            for name, spec in sorted(TOOLS.items())]
    if any(not r["tier"] or not r["scope"] for r in rows):
        raise ValueError("tool without tier/scope")
    return {"tools": rows, "count": len(rows),
            "forbidden_absent": sorted(FORBIDDEN),
            "note": "publish/spend/destructive/shell/eval do not "
                    "exist as tools; owner-only signed jobs only"}
