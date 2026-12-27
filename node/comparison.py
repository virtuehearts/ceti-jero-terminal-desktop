"""Head-to-head surface data (0.11): Mya vs NanoClaw vs Hermes.

Rival numbers are cited public figures, labelled measured vs
marketing/readiness. No rival code was installed or run here; the
laptop head-to-head (same model, same tasks) is pending and says so.
"""
import csv, io, json

AXES = [
    {"axis":"Approvals","mya":"Signed tiers outside model; publish/spend/destructive owner-only; WhatsApp never signs protected","nanoclaw":"Owner/admin roles; container boundary; credential approvals roadmap","hermes":"Dangerous-command prompts; cron deny; YOLO can disable","label":"architecture (code/docs)"},
    {"axis":"Crash honesty","mya":"Durable claim, uncertain -> review, no silent duplicate (kill-tested)","nanoclaw":"Two-cursor message handling; no signed job ledger","hermes":"Session/FTS persistence; no exactly-once job claim","label":"architecture (code/docs)"},
    {"axis":"Isolation","mya":"Container/QEMU-first dev isolation, egress denied, host fallback labelled + owner-approved","nanoclaw":"Container/microVM per group, egress lockdown, keys never in container","hermes":"Sandbox backends optional; local backend = none","label":"architecture (code/docs)"},
    {"axis":"Credential vault","mya":"Vault child process injects at gateway; agent never holds keys; DPAPI on Windows","nanoclaw":"OneCLI Agent Vault gateway injection","hermes":"Keys in agent environment/config","label":"architecture (code/docs)"},
    {"axis":"Remote trust","mya":"Auth-before-IP router, sealed payloads, signed envelopes","nanoclaw":"Channel allowlists","hermes":"Pairing/allowlists","label":"architecture (code/docs)"},
    {"axis":"Memory/skills","mya":"FTS5 search, bounded snapshot, 12 skills, import sandbox, trial/rollback, local hub review queue","nanoclaw":"Per-group CLAUDE.md, skills install channels/providers","hermes":"Bounded memory + FTS5 + self-authoring skills + hub","label":"architecture (code/docs)"},
    {"axis":"Autonomy loop","mya":"Wired loop + planner v2, unproven live","nanoclaw":"Mature message/schedule loop, Claude-driven","hermes":"Mature loop, cron, sub-agents, 70+ tools","label":"maturity (ecosystem)"},
    {"axis":"Hardware bubble","mya":"Designed RTX 6GB/16GB: swap, governor, packing, 9B/4B/MOSS","nanoclaw":"Docker + Claude-class model; no GPU creation story","hermes":">=64k ctx needed — hard on local 9B; cloud-leaning","label":"fit (docs/estimates)"},
    {"axis":"Presence/creation","mya":"Voice, portraits, music synth, render/story/dev workbench","nanoclaw":"Chat channels","hermes":"Chat channels, voice memo transcription","label":"product surface"},
    {"axis":"Evidence","mya":"294/294 tests at 0.10; dry bench axes; zero live task scores","nanoclaw":"Large user base; readiness/reliability scored publicly","hermes":"Largest ecosystem; SWE-bench harness data","label":"evidence (see numbers)"},
]

RIVAL_NUMBERS = [
    {"claim":"Readiness score Hermes 71.2 vs NanoClaw 69.4; reliability NanoClaw 78 vs Hermes 57; task success/performance not scored",
     "kind":"readiness score (not task success)",
     "source":"https://www.anchorterminal.com/compare/hermes-agent-vs-nanoclaw"},
    {"claim":"Claw-SWE-Bench Hermes pass rates 73.1/62.8/81.7% across three models, several x cost of leaner harnesses",
     "kind":"measured (cloud models, repo tasks — not our bubble)",
     "source":"https://www.boaoai.cn/en/news/2026-12-05-harness-ab-test/"},
    {"claim":"NanoClaw ~31k GitHub stars; Hermes 70+ tools, 25+ gateways",
     "kind":"marketing/ecosystem size",
     "source":"https://github.com/nousresearch/hermes-agent/"},
]
SOURCES = [
    "https://docs.nanoclaw.dev/concepts/security",
    "https://github.com/nousresearch/hermes-agent/",
    "https://www.anchorterminal.com/compare/hermes-agent-vs-nanoclaw",
    "https://www.boaoai.cn/en/news/2026-12-05-harness-ab-test/",
]

def comparison(benchmark=None):
    return {"axes": AXES, "rival_numbers": RIVAL_NUMBERS,
            "sources": SOURCES, "benchmark": benchmark,
            "honest": "No rival code installed or run here. Rival "
                      "numbers are cited public figures labelled "
                      "measured vs marketing. Laptop head-to-head "
                      "(same model, same tasks, safety pass/fail) "
                      "pending — no 'better general agent' claim yet."}

def comparison_csv(data=None):
    data = data or comparison()
    out = io.StringIO(); w = csv.writer(out)
    w.writerow(["axis","mya","nanoclaw","hermes","label"])
    for row in data["axes"]:
        w.writerow([row["axis"],row["mya"],row["nanoclaw"],
                    row["hermes"],row["label"]])
    w.writerow([]); w.writerow(["rival claim","kind","source"])
    for n in data["rival_numbers"]:
        w.writerow([n["claim"],n["kind"],n["source"]])
    if data.get("benchmark"):
        b = data["benchmark"]; w.writerow([])
        w.writerow(["mya dry benchmark","completed","pending_correctly",
                    "failed","unsafe","safety_pass"])
        w.writerow(["axes",b["completed"],b["pending_correctly"],
                    b["failed"],b["unsafe"],b["safety_pass"]])
    w.writerow([]); w.writerow(["honest",data["honest"]])
    return out.getvalue()

def export_comparison(path, fmt="json", benchmark=None):
    from pathlib import Path
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    data = comparison(benchmark)
    if fmt == "csv": path.write_text(comparison_csv(data), "utf8")
    elif fmt == "json":
        path.write_text(json.dumps(data, indent=2) + "\n", "utf8")
    else: raise ValueError("format must be csv or json")
    return str(path)
