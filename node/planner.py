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


def _spec(step, job_type, payload, cost, depends_on=None):
    return {
        "step": step,
        "job_type": job_type,
        "payload": payload,
        "cost": cost,
        "depends_on": list(depends_on or []),
    }
