"""LoRAs shipped with the CETI Jero Terminal release.

The JT pixel style LoRA (trigger `jtpixel`) is a bundled release
asset for the MOSS uncensored stack. Training completed 2026-12-27; the 148MB GGUF is not committed
to git — the manifest pins its sha256/size and a private Drive
fetch route, and the loader verifies the hash before any use.
Release packaging verifies the hash and fails loud if missing.
"""

import hashlib
import json
from pathlib import Path

MANIFEST_SCHEMA = "ceti-lora-manifest/1"
REQUIRED = ("name", "trigger", "train_base", "generate_on", "files",
            "license")


def manifest_path(root):
    return Path(root) / "loras" / "manifest.json"


def load_manifest(root):
    path = manifest_path(root)
    if not path.exists():
        raise FileNotFoundError(f"LoRA manifest missing: {path}")
    data = json.loads(path.read_text("utf-8"))
    validate_manifest(data)
    return data


def validate_manifest(data):
    if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("unknown LoRA manifest schema")
    loras = data.get("loras")
    if not isinstance(loras, list) or not loras:
        raise ValueError("manifest has no loras")
    for lora in loras:
        if not isinstance(lora, dict) or not isinstance(lora.get("files"), dict):
            raise ValueError("invalid LoRA manifest entry")
        filename = lora["files"].get("gguf")
        if (not isinstance(filename, str) or not filename.lower().endswith(".gguf")
                or any(ch in filename for ch in ("/", "\\", ":", "\0"))
                or not isinstance(lora.get("label"), str)):
            raise ValueError("invalid LoRA file or label")
        if lora.get("status") == "ready" and (type(lora.get("size_bytes")) is not int
                                               or lora["size_bytes"] < 1):
            raise ValueError("missing LoRA size")
        for key in REQUIRED:
            if not lora.get(key):
                raise ValueError(f"lora missing {key}: {lora.get('name')}")
        if lora.get("status") == "ready" and not lora.get("sha256"):
            raise ValueError(
                f"{lora['name']} marked ready without sha256")
    return data


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lora_status(root, name="jtpixel-style"):
    """Honest status: pending / ready / missing / hash-mismatch."""
    try:
        manifest = load_manifest(root)
    except (OSError, ValueError) as exc:
        return {"name": name, "status": "manifest-error",
                "label": f"{name} LoRA: manifest error ({exc})"}
    lora = next((x for x in manifest["loras"] if x["name"] == name), None)
    if lora is None:
        return {"name": name, "status": "unknown",
                "label": f"{name} LoRA: not in manifest"}
    gguf = Path(root) / "loras" / lora["files"]["gguf"]
    if lora.get("status") != "ready":
        return {"name": name, "status": "pending", "trigger": lora["trigger"],
                "label": f"{lora['label']}: pending training "
                         f"(trigger {lora['trigger']})",
                "lora": lora}
    if not gguf.exists():
        dl = lora.get("download") or {}
        return {"name": name, "status": "download-required",
                "trigger": lora["trigger"], "sha256": lora.get("sha256"),
                "size_bytes": lora.get("size_bytes"),
                "label": f"{lora['label']}: trained, fetch on first use "
                         f"({dl.get('route', 'see manifest')}), "
                         f"sha256 {str(lora.get('sha256'))[:12]}…",
                "lora": lora}
    try:
        actual = sha256_file(gguf)
        size = gguf.stat().st_size
    except OSError as exc:
        return {"name": name, "status": "unreadable",
                "label": f"{name}: check GGUF file and permissions ({type(exc).__name__})"}
    if actual != lora["sha256"]:
        return {"name": name, "status": "hash-mismatch",
                "label": f"{lora['label']}: HASH MISMATCH — do not ship",
                "lora": lora, "actual_sha256": actual}
    return {"name": name, "status": "ready", "trigger": lora["trigger"],
            "sha256": actual, "size_bytes": size,
            "label": f"{lora['label']}: ready · sha256 {actual[:12]}…",
            "lora": lora, "path": str(gguf)}


PLANNER_LORA = "planner-9b-heretic"


def _planner_root(root):
    # Home root is the release root in production; fixtures use a
    # temp home, so fall back to the package root shipping loras/.
    if manifest_path(root).exists():
        return root
    return Path(__file__).resolve().parent.parent


def planner_lora_status(root):
    """Planner LoRA slot status (hash-verified, same gate as render)."""
    return lora_status(_planner_root(root), PLANNER_LORA)


def planner_launch_args(root):
    """llama-server args for the planner LoRA; fail loud if not ready.

    The adapter only loads on its exact base (Qwen3.5-9B heretic);
    enabling it for any other base is refused by the caller.
    """
    status = planner_lora_status(root)
    if status["status"] != "ready":
        raise ValueError(
            f"Planner LoRA is {status['status']} — refusing to enable "
            f"({status['label']}). Fetch/install the hash-verified "
            "GGUF into loras/ first.")
    return ["--lora", status["path"]]


def stack_for_render(root, project=None, use_jtpixel=None, weight=None):
    """LoRA stack for a render job.

    Default: jtpixel stacked on the MOSS uncensored stack for Jero
    Terminal project renders. Toggleable per job. If enabled but the
    artifact is still pending, fail loud rather than silently render
    without the style the job asked for.
    """
    manifest = load_manifest(root)
    lora = next(x for x in manifest["loras"] if x["name"] == "jtpixel-style")
    if use_jtpixel is None:
        use_jtpixel = project in (lora.get("default_for_projects") or [])
    if not use_jtpixel:
        return {"enabled": False, "loras": [], "prompt_tag": "",
                "trigger": ""}
    status = lora_status(root, lora["name"])
    if status["status"] != "ready":
        raise ValueError(
            f"{lora['label']} is {status['status']} — training outputs "
            "is not installed in loras/ yet. Run tools/fetch_lora.py "
            "(verifies sha256), or render with jtpixel off.")
    weight = lora.get("default_weight", 1.0) if weight is None else weight
    stem = Path(lora["files"]["gguf"]).stem
    return {
        "enabled": True,
        "loras": [{
            "name": lora["name"],
            "trigger": lora["trigger"],
            "file": lora["files"]["gguf"],
            "sha256": status["sha256"],
            "weight": weight,
            "stacks_with": lora.get("stacks_with", []),
        }],
        "prompt_tag": f"<lora:{stem}:{weight}>",
        "trigger": lora["trigger"],
    }


def sidecar_records(stack):
    """Gallery JSON sidecar LoRA records from a render stack."""
    return [dict(record) for record in stack.get("loras", [])]


def package_check(root):
    """Release gate: every manifest LoRA present + hash-verified.

    Raises with a plain message when anything is missing — a release
    without its LoRA does not ship silently.
    """
    try:
        manifest = load_manifest(root)
    except (ValueError, OSError) as exc:
        raise ValueError("release blocked: check loras/manifest.json and permissions") from exc
    checked = []
    for lora in manifest["loras"]:
        status = lora_status(root, lora["name"])
        if status["status"] != "ready":
            raise ValueError(
                f"release blocked: {lora['label']} is "
                f"{status['status']} ({status['label']}). "
                "Fetch the artifact into loras/ with "
                "tools/fetch_lora.py (sha256-verified), then package.")
        checked.append(status)
    return checked

def second_lora_check(root, name, sha256):
    """A second LoRA stacks only if pinned in the manifest with
    exactly this hash; otherwise plain refusal (improvement 3)."""
    manifest = load_manifest(root)
    for lora in manifest.get("loras", []):
        if lora.get("name") == name:
            pinned = (lora.get("files") or {}).get("sha256") or lora.get("sha256")
            if pinned and pinned == sha256:
                return {"ok": True, "name": name, "sha256": sha256}
            return {"ok": False, "reason": f"{name} hash not pinned"}
    return {"ok": False, "reason": f"{name} not pinned"}
