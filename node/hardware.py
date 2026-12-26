"""Maximise the laptop: RTX 3060 6 GB VRAM + 16 GB RAM.

Budgets per workload, residency/eviction policy, queue packing so
the GPU is never idle while jobs wait, RAM headroom guard, presets.
Real readings come from probes (nvidia-smi, OS memory); anything a
probe cannot read is unknown, never invented. Laptop proof pending:
this box has no GPU, so probe parsing is tested on fixture output.
"""

import shutil
import subprocess

VRAM_TOTAL_MB = 6144
RAM_TOTAL_MB = 16384
RAM_HEADROOM_MB = 2560  # Windows + app + page cache breathing room

# Estimated residency footprints (MB). Estimates, labelled as such;
# real readings replace them when probes are available.
WORKLOADS = {
    "heretic": {"label": "Heretic 4B chat", "vram_mb": 2900,
                "ram_mb": 1800, "device": "gpu"},
    "gemma-vision": {"label": "Gemma 3 4B vision", "vram_mb": 3400,
                     "ram_mb": 2000, "device": "gpu"},
    "moss": {"label": "MOSS uncensored render", "vram_mb": 5632,
             "ram_mb": 9000, "device": "gpu"},
    "embeddinggemma": {"label": "EmbeddingGemma memory", "vram_mb": 0,
                       "ram_mb": 700, "device": "cpu"},
    "pockettts": {"label": "PocketTTS Mya-03", "vram_mb": 0,
                  "ram_mb": 900, "device": "cpu"},
}

PRESETS = {
    "balanced": {"resident": ["heretic", "embeddinggemma", "pockettts"],
                 "render_vram_target_mb": 5632,
                 "note": "chat resident; render preempts with notice"},
    "render-max": {"resident": ["embeddinggemma", "pockettts"],
                   "render_vram_target_mb": 5888,
                   "note": "GPU given to MOSS; chat reloads on demand"},
    "chat-max": {"resident": ["heretic", "gemma-vision",
                              "embeddinggemma", "pockettts"],
                 "render_vram_target_mb": 4352,
                 "note": "both chat models warm; renders eco budget"},
}

# Eviction order when a workload needs room: biggest GPU tenant that
# is not the requester goes first; CPU residents (voice/memory) stay.
EVICT_ORDER = ["gemma-vision", "heretic", "moss"]


def budget(preset="balanced", resident=None):
    if preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}")
    resident = list(resident if resident is not None
                    else PRESETS[preset]["resident"])
    vram = sum(WORKLOADS[w]["vram_mb"] for w in resident)
    ram = sum(WORKLOADS[w]["ram_mb"] for w in resident)
    return {
        "preset": preset,
        "resident": resident,
        "vram_used_mb": vram,
        "vram_total_mb": VRAM_TOTAL_MB,
        "vram_free_mb": VRAM_TOTAL_MB - vram,
        "ram_used_mb": ram,
        "ram_total_mb": RAM_TOTAL_MB,
        "ram_free_mb": RAM_TOTAL_MB - ram,
        "ram_headroom_ok": (RAM_TOTAL_MB - ram) >= RAM_HEADROOM_MB,
        "fits_vram": vram <= VRAM_TOTAL_MB,
        "note": PRESETS[preset]["note"],
        "estimates": True,
    }


def eviction_plan(requested, resident):
    """What must unload so `requested` fits VRAM. Render preempts
    chat (with notice); chat never evicts a running render."""
    if requested not in WORKLOADS:
        raise ValueError(f"unknown workload {requested!r}")
    resident = [w for w in resident if w != requested]
    need = WORKLOADS[requested]["vram_mb"]
    used = sum(WORKLOADS[w]["vram_mb"] for w in resident)
    evict = []
    for candidate in EVICT_ORDER:
        if used + need <= VRAM_TOTAL_MB:
            break
        if candidate in resident and candidate != requested:
            if requested != "moss" and candidate == "moss":
                continue  # chat waits for render, never kills it
            evict.append(candidate)
            used -= WORKLOADS[candidate]["vram_mb"]
    fits = used + need <= VRAM_TOTAL_MB
    return {"requested": requested, "evict": evict, "fits": fits,
            "notice": (f"{requested} preempts {', '.join(evict)}"
                       if evict else "")}


def pack_queue(jobs, preset="balanced"):
    """Order waiting jobs so the GPU never idles: renders batch
    together (one model load), small CPU/cloud jobs backfill while
    the GPU is busy, chat stays responsive between batches.

    jobs: [{id, kind, est_minutes}] kind in render/chat/cloud/cpu.
    Returns ordered ids + rationale lines.
    """
    renders = [j for j in jobs if j["kind"] == "render"]
    others = [j for j in jobs if j["kind"] != "render"]
    ordered, rationale = [], []
    if renders:
        ordered.extend(j["id"] for j in renders)
        rationale.append(
            f"{len(renders)} render(s) batched under one MOSS load")
    backfill = [j for j in others if j["kind"] in ("cloud", "cpu")]
    chat = [j for j in others if j["kind"] == "chat"]
    ordered.extend(j["id"] for j in backfill)
    if backfill:
        rationale.append(
            f"{len(backfill)} cloud/CPU job(s) backfill while GPU renders")
    ordered.extend(j["id"] for j in chat)
    if chat:
        rationale.append("chat after batch — Heretic reloads once")
    return {"order": ordered, "rationale": rationale, "preset": preset}


def parse_nvidia_smi(text):
    """Parse `nvidia-smi --query-gpu=memory.used,memory.total,
    utilization.gpu --format=csv,noheader,nounits` output."""
    try:
        used, total, util = [int(x.strip()) for x in text.strip().split(",")]
    except (ValueError, AttributeError):
        return None
    return {"vram_used_mb": used, "vram_total_mb": total,
            "gpu_util_pct": util}


def probe():
    """Real readings where available; unknown shown unknown."""
    reading = {"gpu": None, "ram_free_mb": None, "source": "unknown"}
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.run(
                [exe, "--query-gpu=memory.used,memory.total,"
                      "utilization.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10)
            reading["gpu"] = parse_nvidia_smi(out.stdout)
            if reading["gpu"]:
                reading["source"] = "nvidia-smi"
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        import psutil
        reading["ram_free_mb"] = int(psutil.virtual_memory().available
                                     / (1024 * 1024))
    except ImportError:
        pass
    return reading


def utilisation_lines(state=None, preset="balanced"):
    """Command-center hardware panel lines. Real probe readings when
    the caller supplies them in state['hardware_probe']; otherwise
    budget estimates, labelled estimates."""
    state = state or {}
    probe_data = state.get("hardware_probe") or {}
    gpu = probe_data.get("gpu")
    lines = []
    if gpu:
        lines.append(
            f"VRAM {gpu['vram_used_mb']}/{gpu['vram_total_mb']} MB · "
            f"GPU {gpu['gpu_util_pct']}% (nvidia-smi)")
    else:
        b = budget(preset)
        lines.append(
            f"VRAM budget {b['vram_used_mb']}/{b['vram_total_mb']} MB "
            f"({preset}, estimate — no live reading)")
    if probe_data.get("ram_free_mb") is not None:
        lines.append(f"RAM free {probe_data['ram_free_mb']} MB")
    else:
        b = budget(preset)
        lines.append(
            f"RAM budget {b['ram_used_mb']}/{b['ram_total_mb']} MB "
            "(estimate)")
    lines.append(f"preset {preset} · {PRESETS[preset]['note']}")
    return lines
