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
import math
import re
from pathlib import Path

TIER_RANK = {"auto": 0, "mya": 1, "jero": 2}

# Mirrors envelope.JOB_TYPES (kept local: policy must not import the
# envelope module, which other layers import alongside policy).
KNOWN_JOB_TYPES = (
    "render_batch", "kaggle_launch", "cloud_inference", "research",
    "schedule", "publish", "spend", "destructive", "custom",
    "qemu_worker", "dev_task", "skill_write", "image_edit",
    "github_upload", "story_edit", "web_research", "media_edit",
    "html_edit",
    "memory_index",
)
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_ADULT_RATINGS = {"r_rated", "r-rated", "nsfw", "adult", "18+",
                  "18plus", "explicit"}
_LOCAL_ROUTES = {None, "", "local", "heretic", "moss-uncensored",
                 "moss_uncensored"}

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
        if not isinstance(loaded, dict):
            raise ValueError("policy.json must be a JSON object")
        _deep_merge(policy, loaded)
    _validate_policy(policy)
    return policy


def _deep_merge(base, override):
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def _validate_policy(policy):
    """Fail loud on a malformed policy. trusted_approvers roles must
    be LISTS of node-id strings: a bare string would turn membership
    into a substring check (Neon trust-core)."""
    trusted = policy.get("trusted_approvers")
    if not isinstance(trusted, dict):
        raise ValueError("policy trusted_approvers must be an object")
    for role, approvers in trusted.items():
        if role not in ("mya", "jero"):
            raise ValueError(
                f"policy trusted_approvers: unknown role {role!r}")
        if not isinstance(approvers, list) or not all(
                isinstance(a, str) and a for a in approvers):
            raise ValueError(
                f"policy trusted_approvers.{role} must be a list of "
                "node-id strings")
    caps = policy.get("caps")
    if not isinstance(caps, dict):
        raise ValueError("policy caps must be an object")
    for job_type, cap in caps.items():
        if not isinstance(cap, dict):
            raise ValueError(f"policy caps.{job_type} must be an object")
        for name, value in cap.items():
            if _finite_nonnegative(value) is None:
                raise ValueError(
                    f"policy caps.{job_type}.{name} must be a finite "
                    "non-negative number")


def _finite_nonnegative(value):
    """float(value) for a real finite non-negative JSON number, else
    None (bool, str, NaN, inf, negative)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _quantity(payload, cost, *names):
    """(largest stated value or None, invalid) across payload/cost.

    Present-but-invalid (NaN/inf/negative/non-numeric) flags invalid
    so the caller escalates; taking the max means neither field can
    mask the other (Neon trust-core)."""
    best = None
    invalid = False
    for source in (payload, cost):
        for name in names:
            if name not in source or source[name] is None:
                continue
            number = _finite_nonnegative(source[name])
            if number is None:
                invalid = True
            elif best is None or number > best:
                best = number
    return best, invalid


def classify(envelope, policy=None):
    """Return (tier, reasons) for a verified envelope.

    Cap inputs are adversarial: NaN/inf/negative/non-numeric values
    escalate to jero instead of comparing False against every cap,
    and payload-vs-cost quantities classify by their maximum so
    neither field masks the other (Neon trust-core)."""
    policy = policy or DEFAULT_POLICY
    caps = policy.get("caps", {}) if isinstance(policy, dict) else {}
    if not isinstance(envelope, dict):
        return "jero", ["envelope is not an object"]
    job_type = envelope.get("job_type")
    payload = envelope.get("payload")
    cost = envelope.get("cost")
    tier = "auto"
    reasons = []

    def escalate(to, why):
        nonlocal tier
        if TIER_RANK[to] > TIER_RANK[tier]:
            tier = to
        reasons.append(why)

    if not isinstance(payload, dict) or not isinstance(cost or {}, dict):
        escalate("jero", "payload/cost must be objects")
    payload = payload if isinstance(payload, dict) else {}
    cost = cost if isinstance(cost, dict) else {}

    if job_type not in KNOWN_JOB_TYPES:
        escalate("jero", f"unknown job type {job_type!r} defaults to Jero")

    def flag(name):
        return bool(payload.get(name) or cost.get(name))

    # Hard rules first: never auto, never stop at mya. Flags read
    # from payload AND cost so neither field hides one.
    if job_type in ("publish", "spend", "destructive"):
        escalate("jero", f"{job_type} is always Jero-only")
    if flag("external_publish"):
        escalate("jero", "payload publishes externally")
    if flag("destructive"):
        escalate("jero", "payload is destructive")
    spend, spend_bad = _quantity(payload, cost, "spend_usd")
    if spend_bad:
        escalate("jero", "spend_usd is not a finite non-negative number")
    elif spend:
        escalate("jero", "any paid spend is Jero-only")

    if job_type == "github_upload" or flag("push") or flag("merge"):
        escalate("jero", "GitHub push/merge/upload is Jero-only")
    if job_type == "skill_write":
        existing = payload.get("existing_skill_sha256")
        if payload.get("new_skill") is False and isinstance(existing, str) \
                and _HEX64.match(existing):
            escalate("mya", "skill refinement of an existing skill "
                            "(hash pinned)")
        else:
            # Omission is not refinement: without explicit
            # new_skill=false plus the existing skill's hash, this
            # is a new skill needing Jero's first approval.
            escalate("jero", "new skill needs Jero first approval")
    if job_type == "dev_task":
        escalate("mya", "dev task on mya/* branch; merge/push Jero")
    if job_type == "image_edit":
        escalate("mya", "image edit job")
    if job_type == "story_edit":
        rating = str(payload.get("rating") or "canon").strip().lower()
        if rating in _ADULT_RATINGS:
            routes = [payload.get(k) for k in
                      ("provider", "route", "endpoint", "model")]
            if any(r not in _LOCAL_ROUTES for r in routes):
                escalate("jero", "R-rated story refuses cloud routing")
            else:
                escalate("mya", "R-rated story edit, local uncensored only")
        elif rating == "canon":
            escalate("mya", "canon story edit")
        else:
            escalate("jero", f"unknown story rating {rating!r}")

    if job_type == "render_batch":
        cap = caps.get("render_batch", {})
        images, bad_i = _quantity(payload, cost, "images")
        gpu_hours, bad_g = _quantity(payload, cost, "gpu_hours")
        if bad_i or bad_g:
            escalate("jero", "render images/gpu_hours not finite "
                             "non-negative numbers")
        images, gpu_hours = images or 0, gpu_hours or 0
        if images > cap.get("mya_max_images", 128) or gpu_hours > cap.get("mya_max_gpu_hours", 12.0):
            escalate("jero", f"render batch over Mya cap ({images:g} images, {gpu_hours:g} GPU-hours)")
        elif images > cap.get("auto_max_images", 32) or gpu_hours > cap.get("auto_max_gpu_hours", 3.0):
            escalate("mya", f"render batch over auto cap ({images:g} images, {gpu_hours:g} GPU-hours)")
        else:
            if tier == "auto":
                reasons.append(f"render batch within auto cap ({images:g} images)")

    elif job_type == "kaggle_launch":
        cap = caps.get("kaggle_launch", {})
        gpu_hours, bad_g = _quantity(payload, cost, "gpu_hours")
        if bad_g:
            escalate("jero", "Kaggle gpu_hours not a finite "
                             "non-negative number")
        gpu_hours = gpu_hours or 0
        if gpu_hours > cap.get("mya_max_gpu_hours", 4.0):
            escalate("jero", f"Kaggle job {gpu_hours:g} GPU-hours over Mya cap {cap.get('mya_max_gpu_hours', 4.0)}")
        else:
            escalate("mya", f"Kaggle launch within Mya cap ({gpu_hours:g} GPU-hours)")
        remaining, bad_r = _quantity(payload, cost, "quota_remaining_hours")
        if bad_r:
            escalate("jero", "quota_remaining_hours not a finite "
                             "non-negative number")
        elif remaining is not None and gpu_hours > remaining:
            escalate("jero", "Kaggle job exceeds stated remaining quota")

    elif job_type == "cloud_inference":
        cap = caps.get("cloud_inference", {})
        provider = payload.get("provider")
        model = payload.get("model", "")
        tokens, bad_t = _quantity(payload, cost,
                                  "estimated_tokens", "max_tokens")
        if bad_t:
            escalate("jero", "cloud token count not a finite "
                             "non-negative number")
        tokens = tokens or 0
        free = cost.get("free_tier") is True and _is_free_route(provider, model)
        if not free:
            escalate("jero", f"cloud route {provider}/{model} is not a confirmed free route")
        elif tokens > cap.get("mya_max_tokens", 200000):
            escalate("jero", f"cloud job {tokens:g} tokens over Mya cap {cap.get('mya_max_tokens', 200000)}")
        elif tokens > cap.get("auto_max_tokens", 20000):
            escalate("mya", f"free cloud job {tokens:g} tokens over auto cap {cap.get('auto_max_tokens', 20000)}")
        else:
            if tier == "auto":
                reasons.append(f"free cloud job within auto cap ({provider}/{model}, {tokens:g} tokens)")

    elif job_type == "research":
        cap = caps.get("research", {})
        minutes, bad_m = _quantity(payload, cost, "minutes")
        if bad_m:
            escalate("jero", "research minutes not a finite "
                             "non-negative number")
        minutes = minutes or 0
        if minutes > cap.get("mya_max_minutes", 480):
            escalate("jero", f"research {minutes:g} min over Mya cap")
        elif minutes > cap.get("auto_max_minutes", 60):
            escalate("mya", f"research {minutes:g} min over auto cap")
        else:
            if tier == "auto":
                reasons.append(f"research within auto cap ({minutes:g} min)")

    elif job_type == "schedule":
        action = payload.get("action", "create")
        if action == "repeat":
            # approved_ref is self-declared; classify cannot verify
            # it names an approved, unrevoked, matching schedule, so
            # repeats need Mya approval like creates (Neon).
            escalate("mya", "schedule repeat needs Mya approval "
                            "(approved_ref is not verifiable here)")
        elif action in ("create", "change", "delete", "disable"):
            escalate("mya", f"schedule {action} needs Mya approval")
        else:
            escalate("mya", f"unknown schedule action {action!r}")

    elif job_type == "qemu_worker":
        cap = caps.get("qemu_worker", {})
        vcpus, bad_v = _quantity(payload, cost, "vcpus")
        ram, bad_ram = _quantity(payload, cost, "ram_mb")
        minutes, bad_m = _quantity(payload, cost,
                                   "time_budget_minutes", "minutes")
        if bad_v or bad_ram or bad_m:
            escalate("jero", "worker vcpus/ram/minutes not finite "
                             "non-negative numbers")
        if vcpus == 0 or ram == 0 or minutes == 0:
            escalate("jero", "worker vcpus/ram/minutes stated as zero")
        vcpus = 1 if vcpus is None else vcpus
        ram = 2048 if ram is None else ram
        if flag("needs_login") or flag("purchase") \
                or flag("external_publish"):
            escalate("jero", "worker login/purchase/publish is Jero-only; "
                             "credentials never enter the guest")
        # Only this payload field actually starts the worker watchdog.
        elif payload.get("time_budget_minutes") is None:
            escalate("jero", "unlimited-time worker is Jero-only "
                             "(24h safety ceiling still applies)")
        elif vcpus > cap.get("mya_max_vcpus", 2) \
                or ram > cap.get("mya_max_ram_mb", 4096) \
                or minutes > cap.get("mya_max_minutes", 480):
            escalate("jero", f"worker over Mya cap ({vcpus:g} vCPU, "
                             f"{ram:g} MB, {minutes:g} min)")
        else:
            escalate("mya", f"bounded worker within Mya cap ({vcpus:g} vCPU, "
                            f"{ram:g} MB, {minutes:g} min, "
                            f"model {payload.get('model', 'heretic')})")

    elif job_type == "web_research":
        minutes, bad_m = _quantity(payload, cost, "minutes")
        if bad_m:
            escalate("jero", "web research minutes not finite non-negative")
        minutes = minutes or 30
        if flag("needs_login") or flag("purchase") or flag("download_media"):
            escalate("jero", "web login/purchase/media-download is Jero-only; credentials never enter guest/fetch")
        elif minutes > 120:
            escalate("jero", f"web research {minutes:g} min over Mya cap")
        else:
            escalate("mya", "web/YouTube research: public egress, untrusted sources")
    elif job_type == "media_edit":
        minutes, bad_m = _quantity(payload, cost, "minutes")
        if bad_m:
            escalate("jero", "media minutes not finite non-negative")
        if flag("overwrite") or flag("destructive"):
            escalate("jero", "ffmpeg overwrite/destructive is Jero-only")
        elif (minutes or 0) > 120:
            escalate("jero", "ffmpeg job over Mya cap")
        else:
            escalate("mya", "ffmpeg allowlisted media edit, scoped roots")
    elif job_type == "html_edit":
        if flag("external_publish") or flag("push"):
            escalate("jero", "HTML publish/push is Jero-only")
        else:
            escalate("mya", "scoped HTML edit + preview; publish stays Jero")
    elif job_type == "memory_index":
        if flag("external") or flag("cloud_embed"):
            escalate("jero", "memory embedding stays local; external embed is Jero-only")
        else:
            escalate("mya", "local vector-memory index (EmbeddingGemma on laptop)")
    elif job_type == "custom":
        escalate("mya", "custom jobs need at least Mya approval")

    return tier, reasons


def _is_free_route(provider, model):
    if not isinstance(provider, str) or not isinstance(model, str):
        return False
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
    if not isinstance(envelope, dict):
        return True
    payload = envelope.get("payload") or {}
    cost = envelope.get("cost") or {}
    if not isinstance(payload, dict):
        payload = {}
    if not isinstance(cost, dict):
        cost = {}
    return bool(
        tier == "jero"
        or envelope.get("job_type") in ("publish", "spend", "destructive",
                                        "github_upload")
        or payload.get("external_publish") or payload.get("destructive")
        or payload.get("merge") or payload.get("push")
        or cost.get("external_publish") or cost.get("destructive")
        or cost.get("merge") or cost.get("push"))


def _trusted_list(policy, role):
    """Trusted approvers for a role; [] on wrong policy shape. A
    string must never become a substring test (Neon)."""
    trusted = (policy or DEFAULT_POLICY).get("trusted_approvers", {})
    if not isinstance(trusted, dict):
        return []
    approvers = trusted.get(role, [])
    if not isinstance(approvers, (list, tuple)):
        return []
    return [a for a in approvers if isinstance(a, str) and a]


def trusted_approvers(policy, role):
    """Public read of the trusted list for a role ([] if malformed)."""
    return _trusted_list(policy, role)


def decision_satisfies(decision, required_tier, policy=None):
    """True when a verified APPROVAL's role covers the tier and the
    approver node id is trusted for that role (fail closed)."""
    if not isinstance(decision, dict) \
            or decision.get("verdict") != "approve":
        return False
    role = decision.get("role")
    if role not in TIER_RANK or required_tier not in TIER_RANK:
        return False
    if TIER_RANK[role] < TIER_RANK[required_tier]:
        return False
    approver = decision.get("approver")
    return isinstance(approver, str) and \
        approver in _trusted_list(policy, role)


def denial_satisfies(decision, policy=None):
    """True when a verified REJECTION comes from any trusted approver
    (0.9.2, Astra #3). Denial is the safe direction: a trusted mya or
    jero approver can stop any tier, including auto. Previously
    decision_satisfies required verdict=approve, so rejections could
    never be recorded or honored."""
    if not isinstance(decision, dict) \
            or decision.get("verdict") != "reject":
        return False
    approver = decision.get("approver")
    if not isinstance(approver, str) or not approver:
        return False
    return any(approver in _trusted_list(policy, role)
               for role in ("mya", "jero"))
