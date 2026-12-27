"""Planner stub: deterministic template decomposition of a goal into an
ordered job graph. This is deliberately not intelligence — it turns a
structured goal into proposal specs with dependencies, and every spec
still goes through signing, policy tiers, and approval. A local model
can later draft the goal structure; it cannot approve its own work.
"""


def plan(goal):
    """goal: dict with 'kind' in {kaggle, render, research, cloud_pipeline, game}.

    Returns a list of specs: {step, job_type, payload, cost, depends_on}
    where depends_on names earlier steps. The CLI signs specs in order,
    resolving step names to envelope hashes.
    """
    kind = goal.get("kind")
    if kind == "kaggle":
        return [
            _spec("draft", "cloud_inference",
                  {"provider": goal.get("draft_provider", "openrouter"),
                   "model": goal.get("draft_model", "openrouter/free"),
                   "task": "draft_notebook", "topic": goal["topic"]},
                  {"estimated_tokens": goal.get("draft_tokens", 8000),
                   "free_tier": True}),
            _spec("launch", "kaggle_launch",
                  {"kernel": goal["kernel"], "private": True},
                  {"gpu_hours": goal.get("gpu_hours", 2.0)},
                  depends_on=["draft"]),
            _spec("analyze", "cloud_inference",
                  {"provider": goal.get("analyze_provider", "openrouter"),
                   "model": goal.get("analyze_model", "openrouter/free"),
                   "task": "analyze_result", "topic": goal["topic"]},
                  {"estimated_tokens": goal.get("analyze_tokens", 8000),
                   "free_tier": True},
                  depends_on=["launch"]),
        ]
    if kind == "render":
        return [
            _spec("render", "render_batch",
                  {"images": goal["images"], "prompts_ref": goal.get("prompts_ref", "")},
                  {"images": goal["images"],
                   "gpu_hours": goal.get("gpu_hours", 1.0)}),
        ]
    if kind == "research":
        specs = [
            _spec("research", "research",
                  {"topic": goal["topic"], "minutes": goal.get("minutes", 30)},
                  {"minutes": goal.get("minutes", 30)}),
        ]
        if not goal.get("cloud_summary"):
            # 0.9.2 (Astra #10): local research stays local unless a
            # cloud step is explicitly enabled in the goal.
            return specs
        return specs + [
            _spec("summarize", "cloud_inference",
                  {"provider": goal.get("provider", "openrouter"),
                   "model": goal.get("model", "openrouter/free"),
                   "task": "summarize_research", "topic": goal["topic"]},
                  {"estimated_tokens": goal.get("tokens", 6000),
                   "free_tier": True},
                  depends_on=["research"]),
        ]
    if kind == "cloud_pipeline":
        specs = []
        previous = None
        for i, stage in enumerate(goal["stages"]):
            step = stage.get("step", f"stage{i + 1}")
            specs.append(_spec(
                step, "cloud_inference",
                {"provider": stage["provider"], "model": stage["model"],
                 "task": stage.get("task", "inference")},
                {"estimated_tokens": stage.get("estimated_tokens", 8000),
                 "free_tier": bool(stage.get("free_tier", True))},
                depends_on=[previous] if previous else [],
            ))
            previous = step
        return specs
    if kind == "game":
        # Jero Terminal planning: draft chapter/art plan, render the
        # art batch, then review against the gallery.
        return [
            _spec("draft", "cloud_inference",
                  {"provider": goal.get("draft_provider", "openrouter"),
                   "model": goal.get("draft_model", "openrouter/free"),
                   "task": "plan_game_chapter",
                   "topic": goal["topic"]},
                  {"estimated_tokens": goal.get("draft_tokens", 12000),
                   "free_tier": True}),
            _spec("art", "render_batch",
                  {"images": goal.get("images", 8),
                   "prompts_ref": goal.get("prompts_ref", "game-plan")},
                  {"images": goal.get("images", 8),
                   "gpu_hours": goal.get("gpu_hours", 1.0)},
                  depends_on=["draft"]),
            _spec("review", "cloud_inference",
                  {"provider": goal.get("review_provider", "openrouter"),
                   "model": goal.get("review_model", "openrouter/free"),
                   "task": "gallery_review", "topic": goal["topic"]},
                  {"estimated_tokens": goal.get("review_tokens", 8000),
                   "free_tier": True},
                  depends_on=["art"]),
        ]
    raise ValueError(f"unknown goal kind: {kind}")


WHY = {"render_batch": "render the image batch", "research": "gather sourced research",
       "cloud_inference": "run the named cloud model step", "kaggle_launch": "launch the private Kaggle kernel",
       "dev_task": "do the dev work on a mya/* branch", "schedule": "create the schedule",
       "custom": "run the custom job", "qemu_worker": "run the isolated worker",
       "image_edit": "edit the image", "story_edit": "edit the story chapter",
       "web_research": "research public web/YouTube sources",
       "media_edit": "edit media with allowlisted ffmpeg ops",
       "html_edit": "edit HTML and preview it"}
PROTECTED_TYPES = {"publish", "spend", "destructive"}

def _spec(step, job_type, payload, cost, depends_on=None, why=None):
    return {
        "step": step,
        "job_type": job_type,
        "payload": payload,
        "cost": cost,
        "depends_on": list(depends_on or []),
        # Plain why (Grok improvement 7): explanation, never authority.
        "why": str(why or WHY.get(job_type, f"run {job_type}"))[:200],
    }

def plan_escalation(specs):
    """Protected steps need an explicit Jero escalation note."""
    bad = [s["step"] for s in specs if s.get("job_type") in PROTECTED_TYPES
           and not s.get("escalation")]
    if bad:
        return f"protected step(s) {', '.join(bad)} need Jero escalation"
    protected = [s["step"] for s in specs if s.get("job_type") in PROTECTED_TYPES]
    return f"Jero escalation: {', '.join(protected)}" if protected else ""

def proposal_summary(spec):
    """Plain creation summary + escalation reason (improvement 3)."""
    payload, cost = spec.get("payload") or {}, spec.get("cost") or {}
    kind = spec.get("job_type")
    if kind == "render_batch":
        n = cost.get("images") or payload.get("images") or "?"
        return f"batch of {n}, seed {payload.get('seed', 'random')}"
    if kind == "story_edit":
        rating = str(payload.get("rating", "canon")).lower()
        return ("adult story edit — escalates to Jero, local only"
                if rating in ("r", "r-rated", "adult") else "canon story edit")
    if kind == "dev_task":
        return f"dev on {payload.get('branch', 'mya/*')} — merge/push stays Jero"
    return spec.get("why") or WHY.get(kind, str(kind))

def resume_from_step(specs, completed_step):
    """New proposal specs after completed_step; no silent continuation."""
    names = [s["step"] for s in specs]
    if completed_step not in names:
        return [], f"unknown completed step {completed_step}"
    rest = specs[names.index(completed_step) + 1:]
    keep = {s["step"] for s in rest}
    out = [_spec(s["step"] + "-resume", s["job_type"], dict(s["payload"]),
                 dict(s["cost"]),
                 [d + "-resume" for d in s["depends_on"] if d in keep],
                 why=s.get("why")) for s in rest]
    return out, (f"resume after {completed_step}: "
                 f"{len(out)} step(s) re-proposed, nothing auto-run")


# --- Planner v2 (0.10) -------------------------------------------------
# A local model may DRAFT goal structure into the template graph.
# The draft is validated hard: known job types only, bounded steps,
# costs capped, dependencies acyclic and earlier-only. Invalid or
# absent model -> deterministic templates. The planner can never
# approve its own work: specs still sign + classify + tier-approve.

JOB_TYPES = {"render_batch", "research", "cloud_inference",
             "kaggle_launch", "dev_task", "schedule", "custom",
             "qemu_worker", "image_edit", "story_edit",
             "web_research", "media_edit", "html_edit"}
MAX_STEPS = 8
COST_CAPS = {"images": 128, "gpu_hours": 12, "minutes": 240,
             "estimated_tokens": 200000}


def validate_draft(draft):
    """Return (specs, problems). Draft: list of spec dicts."""
    problems = []
    if not isinstance(draft, list) or not draft:
        return [], ["draft is not a non-empty list"]
    if len(draft) > MAX_STEPS:
        problems.append(f"too many steps ({len(draft)} > {MAX_STEPS})")
    seen, specs = set(), []
    for i, raw in enumerate(draft[:MAX_STEPS]):
        if not isinstance(raw, dict):
            problems.append(f"step {i} not an object")
            continue
        step = str(raw.get("step") or f"step{i + 1}")
        job_type = raw.get("job_type")
        if job_type in PROTECTED_TYPES and not raw.get("escalation"):
            problems.append(f"{step}: protected {job_type} needs Jero escalation")
            continue
        if job_type not in JOB_TYPES:
            problems.append(f"{step}: unknown job_type {job_type!r}")
            continue
        if step in seen:
            problems.append(f"duplicate step {step}")
            continue
        deps = [d for d in (raw.get("depends_on") or []) if d in seen]
        if len(deps) != len(raw.get("depends_on") or []):
            problems.append(f"{step}: dependency not an earlier step")
        cost = {}
        for key, value in (raw.get("cost") or {}).items():
            if key in COST_CAPS:
                try:
                    value = min(float(value), COST_CAPS[key])
                except (TypeError, ValueError):
                    problems.append(f"{step}: bad cost {key}")
                    continue
                cost[key] = int(value) if float(value).is_integer() else value
            elif key == "free_tier":
                cost[key] = bool(value)
        payload = raw.get("payload") if isinstance(
            raw.get("payload"), dict) else {}
        # Secret-shaped payload keys never ride a plan.
        payload = {k: v for k, v in payload.items()
                   if not any(s in k.lower() for s in
                              ("token", "secret", "password", "api_key"))}
        seen.add(step)
        specs.append(_spec(step, job_type, payload, cost, deps, why=raw.get("why")))
    if problems and not specs:
        return [], problems
    return specs, problems


def plan_v2(goal, model_draft=None):
    """Model draft if valid, else template plan. Returns
    (specs, source, problems); source in model|template."""
    if model_draft is not None:
        specs, problems = validate_draft(model_draft)
        if specs and not problems:
            return specs, "model", []
        fallback_problems = problems or ["empty draft"]
    else:
        fallback_problems = ["no model draft — templates"]
    return plan(goal), "template", fallback_problems


def replan_failed(specs, failed_step, *, max_replans=2, replans_done=0):
    """Bounded re-plan: retry spec for the failed step plus its
    dependents, fresh step names. Never approves anything."""
    if replans_done >= max_replans:
        return [], "replan budget exhausted — owner review"
    by_step = {s["step"]: s for s in specs}
    if failed_step not in by_step:
        return [], f"unknown failed step {failed_step}"
    affected = [failed_step]
    changed = True
    while changed:
        changed = False
        for s in specs:
            if s["step"] not in affected and any(
                    d in affected for d in s["depends_on"]):
                affected.append(s["step"])
                changed = True
    suffix = f"-retry{replans_done + 1}"
    out = []
    for name in affected:
        s = by_step[name]
        out.append(_spec(name + suffix, s["job_type"], dict(s["payload"]),
                         dict(s["cost"]),
                         [d + suffix for d in s["depends_on"]
                          if d in affected]))
    return out, f"replan {replans_done + 1}/{max_replans} for {failed_step}"


# Planner -> tool registry mapping (0.11): every planned job type
# names the allowlisted tool that would carry it, with its tier.
TOOL_FOR_JOB = {
    "render_batch": "render", "research": "research",
    "cloud_inference": "cloud_inference", "kaggle_launch": "kaggle",
    "dev_task": "test_runner", "schedule": "schedule_create",
    "image_edit": "render", "story_edit": "files_write",
    "qemu_worker": "test_runner", "custom": "router_send",
    "web_research": "web_research", "media_edit": "ffmpeg_media",
    "html_edit": "html_edit_preview",
}

def tool_for_step(spec):
    from . import tools as tools_mod
    name = TOOL_FOR_JOB.get(spec.get("job_type"))
    if name is None:
        raise ValueError(f"no allowlisted tool for {spec.get('job_type')}")
    return {"tool": name, "tier": tools_mod.tool_tier(name),
            "scope": tools_mod.TOOLS[name]["scope"]}

# --- Grok build round (0.11.7): signed-budget sub-agents -----------
# A sub-agent is a bounded proposal graph, not a new power: specs are
# validated like model drafts, total cost is capped by an explicit
# budget, and every spec still signs + tier-approves. No spec carries
# an approval flag; a parent cannot approve its own children.

def subagent_proposal(goal, budget, *, parent_step="parent"):
    """Return (specs, problems). Budget caps summed cost per key."""
    if not isinstance(budget, dict) or not budget:
        return [], ["sub-agent needs an explicit budget"]
    caps = {}
    for key, value in budget.items():
        if key not in COST_CAPS:
            return [], [f"unknown budget key {key!r}"]
        try:
            caps[key] = min(float(value), COST_CAPS[key])
        except (TypeError, ValueError):
            return [], [f"bad budget {key}"]
        if caps[key] <= 0:
            return [], [f"budget {key} must be positive"]
    try:
        raw = plan(goal)
    except (KeyError, ValueError) as exc:
        return [], [f"goal not plannable: {exc}"]
    specs, problems = validate_draft(raw)
    if problems:
        return [], problems
    totals = {}
    for spec in specs:
        for key, value in spec["cost"].items():
            if key in COST_CAPS:
                totals[key] = totals.get(key, 0) + float(value)
    over = [f"{k} {totals[k]:g} over budget {caps.get(k, 0):g}"
            for k in totals if totals[k] > caps.get(k, 0)]
    if over:
        return [], over
    for spec in specs:
        spec["payload"] = {**spec["payload"], "subagent": True,
                           "parent_step": parent_step}
        spec["payload"].pop("approved", None)
        spec["payload"].pop("tier", None)
    return specs, []


def natural_schedule_proposal(text, *, now=None):
    """NL schedule text -> one unsigned schedule spec (never approved).

    Parsing lives in scheduler.parse_natural; the result is a normal
    proposal spec that still signs and tier-approves (schedule
    creation is mya-tier, protected job kinds stay owner-only)."""
    from . import scheduler as scheduler_mod
    parsed = scheduler_mod.parse_natural(text)
    return _spec("schedule", "schedule",
                 {"schedule": parsed, "source": "natural-language"},
                 {})
