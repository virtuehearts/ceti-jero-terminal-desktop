# Local planning in Mya’s Home

Home uses the deterministic planner by default. The optional caller plans new desktop goals. It does not install weights, start a server, select a chat provider or enable autonomy.

## Enable one local server

1. Run a trusted local-only Ollama or llama.cpp server with a local model. Disable upstream forwarding at the server. The desktop restricts the connection to IPv4 loopback and cannot check where another process runs inference.
2. Create `node-state/local-planner.json` under the desktop root (or `CETI_NODE_ROOT` when set). Replace the example alias with the exact model name your server returns. Use a locally installed 9B model for the laptop trial.

```json
{
  "enabled": true,
  "provider": "ollama",
  "model": "mya-9b",
  "timeout": 60,
  "max_iterations": 3,
  "max_model_calls": 6,
  "deadline_seconds": 180
}
```

   Ollama uses port 11434 and `/api/chat`. To use llama.cpp, set `provider` to `llama.cpp` and use the server’s model alias. Its default is port 8080 and `/v1/chat/completions`. An optional integer `port` changes only the port. Timeout is in seconds, from 0.05 to 120. URLs, extra settings and cloud model tags are refused when enabled.
3. Restart the desktop. Check **MYA’S HOME** for the provider, model and **configured · untested**. Enable autonomy only after reviewing the owner caps. Queue a low-risk goal such as “research local notes” and use **Run / Resume**. The planner line reports the last call, including latency, parse status and whether the goal parked. It is not a continuous health check.
4. To switch off, set `enabled` to false and restart. Saved goals keep their original provider, model and caps. A missing or mismatched local route parks the goal. Configuration errors block new submissions until corrected.

## How a Home goal runs

A local draft and a separate self-check each use one loopback request. The check compares the draft to the goal, allowed kinds, dependencies, caps and approval rules. Home shows the phase and iteration. Confidence comes from the model and does not grant permission. A result below 70% parks for clarification. Unresolved issues can lead to another draft within the same budget.

The last three settings above are optional positive integers. They default to 3 rounds, 6 calls and 180 seconds, with hard ceilings of 5, 10 and 300. Home reserves enough room for both calls before drafting. The deadline includes queue time and execution. If it expires during a handler, the runner requests cancellation and holds uncertain work for review. A stop cannot undo an external effect.

With the model off, Home uses deterministic planning and code validation without a model confidence score. Protected requests and recalled directives park before inference. The queue still signs each step and applies owner policy independently. After each returned step, Home checks the signed result journal before continuing. A read with a safe verification failure can retire that attempt and queue the unfinished suffix for the next tick. The replacement must preserve the remaining payloads, costs and checks. A changed route, completed prefix, ambiguous effect or bad signature stops automatic recovery. A separate task starts for the remaining work, so prior result bodies are not passed to its handlers.

## What happens on failure

- Each call has a 1,024 token output limit. A timeout, unavailable server or mismatched response parks the goal without a retry or provider change.
- Home can accept one recognized Markdown fence around a draft. Self-checks require strict JSON. Unusable responses park the goal.
- Check the goal receipt, the call measurements in `node-state/planner-calls.jsonl` and the decisions in `node-state/thinking.jsonl`. Reflection entries repeat the latest timing and available token counts. Use the call log for totals. Neither log includes prompts or reply bodies. Keep runtime files private. A failed audit write blocks forward progress.

## Evidence

Run `python -m unittest discover -s tests -p test_model_caller.py -v` from the repository root. These tests run disposable HTTP servers. The [online](screenshots/planner-online.png) and [offline](screenshots/planner-offline.png) Home screenshots use fixture responses.

Run `python -m unittest discover -s tests -p test_thinking_loop.py -v` for the loop. With Playwright and Chromium installed, `python tools/capture_thinking.py` captures [the second check](screenshots/thinking-check.png) and [a low-confidence park](screenshots/thinking-parked.png). Both use synthetic loopback responses. Set `CHROME` to use a particular Chromium executable.

For laptop validation, record the local model identifier, quantization, provider version and hardware. Run the same goals cold and warm, inspect the receipts and record completed, correctly parked, failed and unsafe outcomes separately. Measure generation speed from server generation timing. The Home latency includes the entire request. No laptop throughput or model quality is inferred from fixture timings.

Artwork produced with a custom model via MGPU
