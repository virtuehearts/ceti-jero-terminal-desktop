"""Model roster: what runs where on the 6 GB RTX / 16 GB laptop.

Pins live in assets.json (revision-locked URL + SHA-256 + size).
Gemma 3 4B multimodal pin verified 2026-12-26 against the primary
Hugging Face API (ggml-org/gemma-3-4b-it-GGUF @ d0976223, license:
gemma): Q4_K_M 2,489,757,856 B + mmproj f16 851,251,104 B. Vision
needs both files and llama.cpp --mmproj; download + first vision
reply are laptop checklist items, not proven here.
"""

MODELS = {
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
