# Local model switches

Open Home → Local models. Pick Ollama (127.0.0.1 port 11434) or llama.cpp (127.0.0.1 port 8080), enter the installed model ID, and select planner or chat or both. Review the native confirmation before saving. This does not download weights, test connectivity, enable autonomy or change an approval tier.

Thinking enables the model critique on planner drafts. With it off, the planner gets one draft call. Code validation, protected-action checks and signed verification still apply. Chat uses the same model. Disable both for deterministic operation. A disabled Genesis tab will not redirect your message to another endpoint.

The desktop updates the running Home and clears local chat history. Finish active replies and ticks first. Existing queued work retains its route. Other processes need a restart. The latest 24 signed snapshots live in node-state/desktop-routes.json. Invalid signatures block inference. The file has no external rollback protection. If absent, legacy manual configs still apply, including their ports and limits. Saving replaces those choices with the standard local ports and default inference limits. A fresh install starts off.

The screenshot uses a temporary identity, fixture consent and no inference. Use tools/capture_routes.py with CHROME set to a local Chromium executable and Playwright available.

Planner LoRA (0.11.61): the bundled Qwen3-4B heretic planner
adapter (loras/planner-4b-heretic-lora-f16.gguf, 66,095,296
bytes, sha256 a25782010cf59046b4e8ff9810af87725de60a2ac03be9886a28c57a145f26c5)
enables only through these signed settings: Planner on,
provider llama.cpp, Planner LoRA checked. Saving verifies the
manifest hash and refuses on mismatch; unsigned or legacy
config cannot enable it. Launch llama-server yourself on
Qwen3-4B-heretic-Q4_K_M.gguf with
`--lora loras/planner-4b-heretic-lora-f16.gguf` — the adapter
does not load on the 9B base. Held-out 64: distilled
29/32/1/2, all gated parked; the deterministic code gate
stays regardless. Laptop load/score still owed.
