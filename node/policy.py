"""Approval tiers and caps. Defaults are Jero-changeable in policy.json.

Tiers, lowest to highest: auto < mya < jero.
- auto: runs without a signed decision when every cap holds.
- mya:  needs a signed decision from a node listed under
        trusted_approvers.mya.
- jero: needs a signed decision from a node listed under
        trusted_approvers.jero. Publish, spend, and destructive work
        always lands here, as does anything over a cap.

Over-cap work escalates; it is never silently approved. Cloud jobs name
their provider explicitly and the executor must not switch providers:
there is no automatic cloud fallback.
"""

import json
from pathlib import Path

TIER_RANK = {"auto": 0, "mya": 1, "jero": 2}

DEFAULT_POLICY = {
    "_comment": "Caps are Jero-changeable. trusted_approvers lists node ids "
    "allowed to sign decisions for each tier; empty means fail closed.",
    "trusted_approvers": {"mya": [], "jero": []},
    "caps": {
        "render_batch": {"auto_max_images": 32, "auto_max_gpu_hours": 3.0,
                         "mya_max_images": 128, "mya_max_gpu_hours": 12.0},
        "kaggle_launch": {"mya_max_gpu_hours": 4.0},
        "cloud_inference": {"auto_max_tokens": 20000, "mya_max_tokens": 200000},
        "research": {"auto_max_minutes": 60, "mya_max_minutes": 480},
        "qemu_worker": {"mya_max_vcpus": 2, "mya_max_ram_mb": 4096,
                        "mya_max_minutes": 480},
    },
}

# Verified free routes only (0.9.2, Astra #10). An empty tuple means
# NO model on that provider is verified free here — an envelope
# asserting free_tier is not evidence. NVIDIA/AMD routes classify
# Jero-tier until a specific model is verified and pinned below.
FREE_CLOUD_MODELS = {
    "openrouter": ("openrouter/free",),
    "nvidia": (),
    "amd": (),
}


def load_policy(path=None):
    policy = json.loads(json.dumps(DEFAULT_POLICY))
    if path and Path(path).exists():
        loaded = json.loads(Path(path).read_text("utf-8"))
        _deep_merge(policy, loaded)
    return policy


def _deep_merge(base, override):
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def classify(envelope, policy=None):
    """Return (tier, reasons) for a verified envelope."""
    policy = policy or DEFAULT_POLICY
    caps = policy.get("caps", {})
    job_type = envelope.get("job_type")
    payload = envelope.get("payload") or {}
    cost = envelope.get("cost") or {}
    tier = "auto"
    reasons = []

    def escalate(to, why):
        nonlocal tier
        if TIER_RANK[to] > TIER_RANK[tier]:
            tier = to
        reasons.append(why)

    # Hard rules first: these never auto-approve and never stop at mya.
    if job_type in ("publish", "spend", "destructive"):
        escalate("jero", f"{job_type} is always Jero-only")
    if payload.get("external_publish"):
        escalate("jero", "payload publishes externally")
    if payload.get("destructive"):
        escalate("jero", "payload is destructive")
    if float(cost.get("spend_usd") or 0) > 0:
        escalate("jero", "any paid spend is Jero-only")

    if job_type == "github_upload" or payload.get("push") or payload.get("merge"):
        escalate("jero", "GitHub push/merge/upload is Jero-only")
    if job_type == "skill_write":
        if payload.get("new_skill"):
            escalate("jero", "new skill needs Jero first approval")
        else:
            escalate("mya", "skill refinement")
    if job_type == "dev_task":
        escalate("mya", "dev task on mya/* branch; merge/push Jero")
    if job_type == "image_edit":
        escalate("mya", "image edit job")
    if job_type == "story_edit":
        if payload.get("rating") == "r_rated":
            if payload.get("provider") not in (None, "local"):
                escalate("jero", "R-rated story refuses cloud routing")
            else:
                escalate("mya", "R-rated story edit, local uncensored only")
        else:
            escalate("mya", "canon story edit")

    if job_type == "render_batch":
        cap = caps.get("render_batch", {})
        images = int(payload.get("images") or cost.get("images") or 0)
        gpu_hours = float(cost.get("gpu_hours") or 0)
        if images > cap.get("mya_max_images", 128) or gpu_hours > cap.get("mya_max_gpu_hours", 12.0):
            escalate("jero", f"render batch over Mya cap ({images} images, {gpu_hours} GPU-hours)")
        elif images > cap.get("auto_max_images", 32) or gpu_hours > cap.get("auto_max_gpu_hours", 3.0):
            escalate("mya", f"render batch over auto cap ({images} images, {gpu_hours} GPU-hours)")
        else:
            reasons.append(f"render batch within auto cap ({images} images)")

    elif job_type == "kaggle_launch":
        cap = caps.get("kaggle_launch", {})
        gpu_hours = float(cost.get("gpu_hours") or 0)
        if gpu_hours > cap.get("mya_max_gpu_hours", 4.0):
            escalate("jero", f"Kaggle job {gpu_hours} GPU-hours over Mya cap {cap.get('mya_max_gpu_hours', 4.0)}")
        else:
            escalate("mya", f"Kaggle launch within Mya cap ({gpu_hours} GPU-hours)")
        remaining = cost.get("quota_remaining_hours")
        if remaining is not None and gpu_hours > float(remaining):
            escalate("jero", "Kaggle job exceeds stated remaining quota")

    elif job_type == "cloud_inference":
        cap = caps.get("cloud_inference", {})
        provider = payload.get("provider")
        model = payload.get("model", "")
        tokens = int(cost.get("estimated_tokens") or payload.get("max_tokens") or 0)
        free = bool(cost.get("free_tier")) and _is_free_route(provider, model)
        if not free:
            escalate("jero", f"cloud route {provider}/{model} is not a confirmed free route")
        elif tokens > cap.get("mya_max_tokens", 200000):
            escalate("jero", f"cloud job {tokens} tokens over Mya cap {cap.get('mya_max_tokens', 200000)}")
        elif tokens > cap.get("auto_max_tokens", 20000):
            escalate("mya", f"free cloud job {tokens} tokens over auto cap {cap.get('auto_max_tokens', 20000)}")
        else:
            reasons.append(f"free cloud job within auto cap ({provider}/{model}, {tokens} tokens)")

    elif job_type == "research":
        cap = caps.get("research", {})
        minutes = float(cost.get("minutes") or payload.get("minutes") or 0)
        if minutes > cap.get("mya_max_minutes", 480):
            escalate("jero", f"research {minutes} min over Mya cap")
        elif minutes > cap.get("auto_max_minutes", 60):
            escalate("mya", f"research {minutes} min over auto cap")
        else:
            reasons.append(f"research within auto cap ({minutes} min)")

    elif job_type == "schedule":
        action = payload.get("action", "create")
        if action == "repeat" and payload.get("approved_ref"):
            reasons.append("repeat of an already-approved schedule")
        elif action in ("create", "change", "delete", "disable"):
            escalate("mya", f"schedule {action} needs Mya approval")
        else:
            escalate("mya", f"unknown schedule action {action!r}")

    elif job_type == "qemu_worker":
        cap = caps.get("qemu_worker", {})
        vcpus = int(payload.get("vcpus") or 1)
        ram = int(payload.get("ram_mb") or 2048)
        minutes = payload.get("time_budget_minutes")
        if payload.get("needs_login") or payload.get("purchase") \
                or payload.get("external_publish"):
            escalate("jero", "worker login/purchase/publish is Jero-only; "
                             "credentials never enter the guest")
        elif minutes is None:
            escalate("jero", "unlimited-time worker is Jero-only "
                             "(24h safety ceiling still applies)")
        elif vcpus > cap.get("mya_max_vcpus", 2) \
                or ram > cap.get("mya_max_ram_mb", 4096) \
                or float(minutes) > cap.get("mya_max_minutes", 480):
            escalate("jero", f"worker over Mya cap ({vcpus} vCPU, "
                             f"{ram} MB, {minutes} min)")
        else:
            escalate("mya", f"bounded worker within Mya cap ({vcpus} vCPU, "
                            f"{ram} MB, {minutes} min, "
                            f"model {payload.get('model', 'heretic')})")

    elif job_type == "custom":
        escalate("mya", "custom jobs need at least Mya approval")

    return tier, reasons


def _is_free_route(provider, model):
    known = FREE_CLOUD_MODELS.get(provider)
    if not known:
        return False
    return model in known


def is_free_route(provider, model):
    return _is_free_route(provider, model)


def is_protected(envelope, tier):
    """Owner-only actions: never approvable over WhatsApp (0.9.2).
    Evaluated from the classified tier + payload, not job-type names
    alone, so policy elevations (merge, paid/unverified cloud,
    over-cap) are covered too."""
    payload = envelope.get("payload") or {}
    return bool(
        tier == "jero"
        or envelope.get("job_type") in ("publish", "spend", "destructive",
                                        "github_upload")
        or payload.get("external_publish") or payload.get("destructive")
        or payload.get("merge") or payload.get("push"))


def decision_satisfies(decision, required_tier, policy=None):
    """True when a verified APPROVAL's role covers the tier and the
    approver node id is trusted for that role (fail closed)."""
    if decision.get("verdict") != "approve":
        return False
    role = decision.get("role")
    if TIER_RANK.get(role, -1) < TIER_RANK[required_tier]:
        return False
    trusted = (policy or DEFAULT_POLICY).get("trusted_approvers", {})
    return decision.get("approver") in trusted.get(role, [])


def denial_satisfies(decision, policy=None):
    """True when a verified REJECTION comes from any trusted approver
    (0.9.2, Astra #3). Denial is the safe direction: a trusted mya or
    jero approver can stop any tier, including auto. Previously
    decision_satisfies required verdict=approve, so rejections could
    never be recorded or honored."""
    if decision.get("verdict") != "reject":
        return False
    trusted = (policy or DEFAULT_POLICY).get("trusted_approvers", {})
    approver = decision.get("approver")
    return any(approver in trusted.get(role, [])
               for role in ("mya", "jero"))
