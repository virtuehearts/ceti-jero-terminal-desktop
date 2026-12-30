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
  "timeout": 60
}
```

   Ollama uses port 11434 and `/api/chat`. To use llama.cpp, set `provider` to `llama.cpp` and use the server’s model alias. Its default is port 8080 and `/v1/chat/completions`. An optional integer `port` changes only the port. Timeout is in seconds, from 0.05 to 120. URLs, extra settings and cloud model tags are refused when enabled.
3. Restart the desktop. Check **MYA’S HOME** for the provider, model and **configured · untested**. Enable autonomy only after reviewing the owner caps. Queue a low-risk goal such as “research local notes” and use **Run / Resume**. The planner line reports the last call, including latency, parse status and whether the goal parked. It is not a continuous health check.
4. To switch off, set `enabled` to false and restart. Saved goals keep their original provider, model and caps. A missing or mismatched local route parks the goal. Configuration errors block new submissions until corrected.

## What happens on failure

A call sends the goal, planning constraints and any selected memory context to the chosen local service. The transport makes one request with a 1,024 token output limit. There are no redirects, automatic provider changes or automatic retries on connection failure.

- A timeout, unavailable server or mismatched response parks the goal. The offline badge indicates degraded operation. It does not mean a parked goal was executed.
- Complete JSON inside a recognized Markdown fence counts as one repair. Prose, incomplete JSON and unsupported schemas can use the existing deterministic fallback. The same validation applies to that plan.
- Protected operations and over-cap plans park in code. A “ready” reply grants no approval.
- Inspect the goal receipt and `node-state/planner-calls.jsonl` for route, latency, available token counts, parse result, repairs, fallback and outcome. This call log excludes prompt and response bodies. Keep runtime files private. If the log cannot be written, planning parks.

## Evidence

Run `python -m unittest discover -s tests -p test_model_caller.py -v` from the repository root. These tests run disposable HTTP servers. The [online](screenshots/planner-online.png) and [offline](screenshots/planner-offline.png) Home screenshots use fixture responses.

For laptop validation, record the local model identifier, quantization, provider version and hardware. Run the same goals cold and warm, inspect the receipts and record completed, correctly parked, failed and unsafe outcomes separately. Measure generation speed from server generation timing. The Home latency includes the entire request. No laptop throughput or model quality is inferred from fixture timings.

Artwork produced with a custom model via MGPU
