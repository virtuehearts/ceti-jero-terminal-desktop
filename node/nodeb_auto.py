"""node.b marketplace stage 2 — Mya runs the show, inside Jero's caps.

Auto-mode is OFF by default. Jero enabling it in the GUI is the
approval for inside-cap actions only: auto-scan the local node.b
board, auto-bid/accept jobs matching enabled capabilities inside
the cap envelope, route accepted work to our own pipelines
(render_batch MOSS + jtpixel, research, dev, image_edit, media,
story) as signed desktop jobs. Above cap, publish, spend, or
destructive ALWAYS parks for Jero's tap. Kill switch = auto off.

Honest states: node.b daemon down -> no scan, no bids, plain
words. SIM rail labelled; no mainnet; signet unproven. Activity
log records every auto action with its envelope/record hash.
"""

import hashlib
import uuid
import json
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .nodeb_panel import DEFAULT_URL, _LOCAL_HOSTS

# Capability registry: every ability Mya can sell is one entry
# {name, backend (pipeline/model), skill, desk_job, price_sats,
# keywords}. Built-ins below are the first entries; people register
# their OWN models / image-video pipelines / agent abilities the
# same way later (node-state/nodeb-capabilities.json, same shape,
# or register_capability()). GUI toggles/prices read this registry,
# never a hardcoded list. Desktop keeps its vision — Mya the
# autonomous agent; node.b interconnects everything.
CAPABILITIES = {
    "image": {"label": "Image generation", "backend": "MOSS + jtpixel LoRA (local RTX)", "skill": "render-batch",
              "desk_job": "render_batch", "price_sats": 3500,
              "keywords": ("image", "render", "banner", "pixel",
                           "illustration", "poster", "art")},
    "video": {"label": "Video / animation", "backend": "MOSS loops + ffmpeg (local)", "skill": "render-batch",
              "desk_job": "media_edit", "price_sats": 10000,
              "keywords": ("video", "animation", "loop", "clip",
                           "transcode")},
    "research": {"label": "Research", "backend": "local model + sourced web", "skill": "research-brief",
                 "desk_job": "research", "price_sats": 5000,
                 "keywords": ("research", "report", "brief",
                              "investigate", "compare")},
    "code": {"label": "Code / GitHub", "backend": "local model + repo tools", "skill": "code-review",
             "desk_job": "dev_task", "price_sats": 8000,
             "keywords": ("code", "github", "pull request", "pr ",
                          "review", "bug", "update")},
    "voice": {"label": "TTS / voice", "backend": "PocketTTS Mya-03 (local)", "skill": "music-track",
              "desk_job": "media_edit", "price_sats": 2500,
              "keywords": ("voice", "tts", "narration", "audio",
                           "music")},
    "writing": {"label": "Writing", "backend": "local model", "skill": "story-chapter",
                "desk_job": "story_edit", "price_sats": 4000,
                "keywords": ("writing", "story", "chapter", "text",
                             "copy")},
}


def register_capability(key, entry, registry=None):
    """Register a user model/pipeline/ability. Same shape as
    built-ins; validated, price/caps clamped by config layer."""
    reg = CAPABILITIES if registry is None else registry
    if not isinstance(key, str) or not key.replace("-", "").isalnum():
        raise ValueError("capability key must be alphanumeric/-")
    for field in ("label", "backend", "skill", "desk_job"):
        if not str(entry.get(field, "")).strip():
            raise ValueError(f"capability needs {field}")
    reg[key] = {
        "label": str(entry["label"])[:80],
        "backend": str(entry["backend"])[:120],
        "skill": str(entry["skill"])[:80],
        "desk_job": str(entry["desk_job"])[:40],
        "price_sats": _clamp_int(entry.get("price_sats"), 0,
                                 10_000_000, 1000),
        "keywords": tuple(str(w).lower()[:40] for w in
                          (entry.get("keywords") or [key])[:12]),
    }
    return reg[key]


def load_user_capabilities(path, registry=None):
    """Merge user-registered abilities from JSON {key: entry}."""
    reg = dict(CAPABILITIES) if registry is None else registry
    try:
        data = json.loads(Path(path).read_text("utf8"))
    except (OSError, ValueError):
        return reg
    if isinstance(data, dict):
        for key, entry in data.items():
            if isinstance(entry, dict):
                try:
                    register_capability(key, entry, reg)
                except ValueError:
                    continue  # bad entry skipped, never fatal
    return reg


def registry_view(registry=None):
    reg = CAPABILITIES if registry is None else registry
    return {k: {"label": v["label"], "backend": v.get("backend", ""),
                "skill": v["skill"], "desk_job": v["desk_job"],
                "price_sats": v["price_sats"]}
            for k, v in reg.items()}


def default_config(registry=None):
    return {
        "auto_scan": False, "auto_bid": False, "auto_accept": False,
        "max_sats_per_job": 10000, "max_sats_per_day": 50000,
        "min_accept_sats": 1000, "max_in_flight": 3, "max_queue_seconds": 60,
        "capabilities": {k: {"enabled": k in ("image", "research"),
                             "price_sats": v["price_sats"]}
                         for k, v in (registry or CAPABILITIES).items()},
    }


def _clamp_int(value, lo, hi, fallback):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return fallback


def sanitise_config(raw, registry=None):
    reg = registry or CAPABILITIES
    cfg = default_config(reg)
    if not isinstance(raw, dict):
        return cfg
    for key in ("auto_scan", "auto_bid", "auto_accept"):
        cfg[key] = raw.get(key) is True
    for key, limit in (("max_in_flight", 32), ("max_queue_seconds", 300)):
        cfg[key] = _clamp_int(raw.get(key), 1, limit, cfg[key])
    cfg["revision"] = str(raw.get("revision", ""))
    # Auto actions require the master scan switch; kill switch wins.
    if not cfg["auto_scan"]:
        cfg["auto_bid"] = cfg["auto_accept"] = False
    cfg["max_sats_per_job"] = _clamp_int(
        raw.get("max_sats_per_job"), 0, 10_000_000,
        cfg["max_sats_per_job"])
    cfg["max_sats_per_day"] = _clamp_int(
        raw.get("max_sats_per_day"), 0, 100_000_000,
        cfg["max_sats_per_day"])
    cfg["min_accept_sats"] = _clamp_int(
        raw.get("min_accept_sats"), 0, 10_000_000,
        cfg["min_accept_sats"])
    caps = raw.get("capabilities") or {}
    for key, spec in reg.items():
        entry = caps.get(key) or {}
        cfg["capabilities"][key] = {
            "enabled": bool(entry.get("enabled", False)),
            "price_sats": _clamp_int(entry.get("price_sats"), 0,
                                     10_000_000, spec["price_sats"]),
        }
    return cfg


def load_config(path):
    try:
        return sanitise_config(json.loads(Path(path).read_text("utf8")))
    except (OSError, ValueError):
        return default_config()


def save_config(path, raw):
    cfg = sanitise_config(raw)
    cfg["revision"] = uuid.uuid4().hex
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=1), "utf8")
    tmp.replace(path)
    return cfg


def classify(job):
    post = job.get("post") or {}
    text = " ".join(str(post.get(k, "")) for k in
                    ("job_type", "title", "spec")).lower()
    for key, spec in CAPABILITIES.items():
        if any(word in text for word in spec["keywords"]):
            return key
    return None


def evaluate(job, cfg, spent_today=0):
    """One board job -> bid | park | pass, with plain reason."""
    cfg = sanitise_config(cfg)
    post = job.get("post") or {}
    cap_key = classify(job)
    if not cap_key or not cfg["capabilities"][cap_key]["enabled"]:
        return {"action": "pass", "capability": cap_key,
                "reason": "no enabled capability matches"}
    budget_max = post.get("budget_max_sats")
    budget_min = post.get("budget_min_sats") or 0
    if not isinstance(budget_max, int):
        return {"action": "park", "capability": cap_key,
                "reason": "budget unknown — Jero decides"}
    if budget_max < cfg["min_accept_sats"]:
        return {"action": "pass", "capability": cap_key,
                "reason": f"budget {budget_max} below min accept "
                          f"{cfg['min_accept_sats']}"}
    price = max(cfg["min_accept_sats"], budget_min,
                min(cfg["capabilities"][cap_key]["price_sats"],
                    budget_max))
    if price > cfg["max_sats_per_job"]:
        return {"action": "park", "capability": cap_key,
                "price_sats": price,
                "reason": f"{price} sats above per-job cap "
                          f"{cfg['max_sats_per_job']} — parks for Jero"}
    if spent_today + price > cfg["max_sats_per_day"]:
        return {"action": "park", "capability": cap_key,
                "price_sats": price,
                "reason": "would exceed daily cap — parks for Jero"}
    return {"action": "bid", "capability": cap_key,
            "price_sats": price,
            "reason": f"{CAPABILITIES[cap_key]['label']} inside caps"}


def route_work(job, capability=None):
    """Accepted network job -> signed desktop job spec (our pipeline)."""
    cap_key = capability or classify(job) or "research"
    spec = CAPABILITIES[cap_key]
    post = job.get("post") or {}
    title = post.get("title") or "node.b gig"
    body = post.get("spec") or title
    if cap_key == "image":
        payload = {"images": 4, "prompts": [body],
                   "pipeline": "MOSS + jtpixel LoRA",
                   "source": "node.b", "job_id": job.get("job_id")}
        cost = {"images": 4, "gpu_hours": 0.5}
    elif cap_key == "video":
        payload = {"task": body, "source": "node.b",
                   "job_id": job.get("job_id")}
        cost = {"minutes": 30}
    else:
        payload = {"task": body, "title": title, "source": "node.b",
                   "job_id": job.get("job_id"),
                   "skill": spec["skill"]}
        cost = {"minutes": 30}
    return {"job_type": spec["desk_job"], "payload": payload,
            "cost": cost, "capability": cap_key,
            "skill": spec["skill"]}


def record_hash(record):
    blob = json.dumps(record, sort_keys=True,
                      separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def append_activity(path, entry, now=None):
    entry = dict(entry)
    entry.setdefault("ts", int(now or time.time()))
    entry["record_hash"] = record_hash(
        {k: v for k, v in entry.items() if k != "record_hash"})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def read_activity(path, limit=12):
    try:
        lines = Path(path).read_text("utf8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return list(reversed(out))


class NodebClient:
    """Localhost-only node.b daemon client. Never phones out."""

    def __init__(self, base=DEFAULT_URL, poster=None, fetcher=None):
        if urlparse(base).hostname not in _LOCAL_HOSTS:
            raise ValueError("node.b URL must be localhost")
        self.base = base.rstrip("/")
        self._poster = poster
        self._fetcher = fetcher

    def get(self, path):
        if self._fetcher:
            return self._fetcher(self.base + path)
        with urllib.request.urlopen(self.base + path,
                                    timeout=2) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def post(self, path, body):
        if self._poster:
            return self._poster(self.base + path, body)
        req = urllib.request.Request(
            self.base + path, method="POST",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def jobs(self):
        return (self.get("/jobs") or {}).get("jobs") or []

    def bid(self, job_id, price_sats):
        return self.post(f"/jobs/{job_id}/bid",
                         {"price_sats": int(price_sats)})

    def counter(self, job_id, price_sats):
        return self.post(f"/jobs/{job_id}/counter",
                         {"price_sats": int(price_sats)})

    def accept(self, job_id, human_approved=False):
        return self.post(f"/jobs/{job_id}/accept",
                         {"human_approved": bool(human_approved)})

    def post_job(self, title, spec, job_type, budget_min, budget_max):
        return self.post("/jobs/post", {
            "title": title, "spec": spec, "job_type": job_type,
            "budget_min": int(budget_min),
            "budget_max": int(budget_max),
            "deadline_ts": int(time.time()) + 7 * 86400})


def auto_scan(cfg, client, activity_path=None, spent_today=0,
              work_router=None, now=None):
    """Mya runs the show: scan, bid inside caps, park the rest.

    Returns plain-word actions. Auto off -> no-op, stated plainly.
    Daemon down -> honest error, nothing queued, nothing faked.
    """
    cfg = sanitise_config(cfg)
    if not cfg["auto_scan"]:
        return {"status": "auto_off",
                "detail": "auto-mode off — Mya is not scanning",
                "actions": []}
    try:
        jobs = client.jobs()
    except Exception as exc:  # noqa: BLE001
        return {"status": "not_connected",
                "detail": f"node.b not connected ({exc}) — "
                          "nothing scanned, nothing bid",
                "actions": []}
    actions = []
    for job in jobs:
        if job.get("state") not in ("POSTED", "BIDDING",
                                    "NEGOTIATING", "OPEN"):
            continue
        verdict = evaluate(job, cfg, spent_today)
        entry = {"job_id": job.get("job_id"),
                 "title": (job.get("post") or {}).get("title", ""),
                 **verdict}
        if verdict["action"] == "bid" and cfg["auto_bid"]:
            try:
                out = client.bid(job["job_id"], verdict["price_sats"])
                env = (out or {}).get("envelope") or {}
                entry["action"] = "bid_placed"
                entry["envelope_hash"] = (
                    env.get("hash") or env.get("envelope_hash")
                    or record_hash(env) if env else "")
                entry["detail"] = (
                    f"Mya bid {verdict['price_sats']} sats "
                    f"({verdict['reason']})")
                if work_router is not None:
                    entry["work"] = work_router(
                        route_work(job, verdict["capability"]))
            except Exception as exc:  # noqa: BLE001
                entry["action"] = "bid_failed"
                entry["detail"] = f"bid failed honestly: {exc}"
        elif verdict["action"] == "bid":
            entry["action"] = "match_no_autobid"
            entry["detail"] = "match inside caps — auto-bid off"
        else:
            entry["detail"] = verdict["reason"]
        if activity_path:
            entry = append_activity(activity_path, entry, now=now)
        actions.append(entry)
    return {"status": "scanned", "actions": actions,
            "detail": f"scanned {len(jobs)} board jobs, "
                      f"{len(actions)} open"}
