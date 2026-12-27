"""Model roster: what runs where on the 6 GB RTX / 16 GB laptop.

Pins live in assets.json (revision-locked URL + SHA-256 + size).
Gemma 3 4B multimodal pin verified 2026-12-26 against the primary
Hugging Face API (ggml-org/gemma-3-4b-it-GGUF @ d0976223, license:
gemma): Q4_K_M 2,489,757,856 B + mmproj f16 851,251,104 B. Vision
needs both files and llama.cpp --mmproj; download + first vision
reply are laptop checklist items, not proven here.
"""

MODELS = {
    "heretic-9b": {
        "label": "Qwen3.5-9B heretic · Q4_K_M (default chat/code)",
        "asset": "Qwen3.5-9B-heretic-Q4_K_M.gguf",
        "mmproj": "mmproj-Qwen3.5-9B-heretic-Q8_0.gguf",
        "role": "default local chat, code, agent turns; vision "
                "with mmproj",
        "vision": True,
        "license": "apache-2.0",
        "source": "FadedRedStar/Qwen3.5-9B-heretic-GGUF "
                  "@ df0a5cba (coder3101 heretic, refusals 10/100, "
                  "KL 0.1334 self-reported)",
    },
    "heretic": {
        "label": "Heretic · 4B (chat/code)",
        "asset": "Qwen3-4B-heretic-Q4_K_M.gguf",
        "role": "local chat, code, agent turns",
        "vision": False,
    },
    "gemma-vision": {
        "label": "Gemma 3 · 4B vision (chat + image input)",
        "asset": "gemma-3-4b-it-Q4_K_M.gguf",
        "mmproj": "mmproj-gemma-3-4b-it-f16.gguf",
        "role": "vision analysis, WhatsApp image questions, planning",
        "vision": True,
        "license": "gemma",
    },
    "moss": {
        "label": "MOSS-Image-Uncensored · Q8 (images)",
        "asset": "MOSS-Image-Uncensored-Q8_0.gguf",
        "role": "image generation, gallery sidecars",
        "vision": False,
    },
    "embeddinggemma": {
        "label": "EmbeddingGemma · 300M (memory)",
        "asset": "embeddinggemma-300M-Q8_0.gguf",
        "role": "vector memory on CPU",
        "vision": False,
    },
}


def select(name):
    if name not in MODELS:
        raise ValueError(f"unknown model {name!r}; choose from "
                         + ", ".join(sorted(MODELS)))
    return MODELS[name]


def launch_args(model_key, mode="full-vram", cpu=False, device=None):
    """llama-server args for a chat model residency mode (0.9).
    9B full-vram: all layers, 8k ctx, q8 KV, flash attention.
    9B hybrid: 24 layers GPU, 32k ctx, rest in RAM (slower).
    4B fallback: all layers, 4k ctx as before."""
    from .hardware import RESIDENCY_MODES
    if cpu:
        return ["-c", "4096", "-ngl", "0", "--device", "none"]
    dev = ["--device", device] if device else []
    if model_key == "heretic-9b":
        m = RESIDENCY_MODES[mode]
        return ["-c", str(m["ctx"]), "-ngl", str(m["ngl"]),
                "-fa", "on", "--cache-type-k", m["kv"],
                "--cache-type-v", m["kv"]] + dev
    return ["-c", "4096", "-ngl", "all"] + dev
