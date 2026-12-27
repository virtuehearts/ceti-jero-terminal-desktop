"""Head-to-head surface data (0.11): Mya vs NanoClaw vs Hermes.

Rival numbers are cited public figures, labelled measured vs
marketing/readiness. No rival code was installed or run here; the
laptop head-to-head (same model, same tasks) is pending and says so.
"""
import csv, io, json

AXES = [
    {"axis":"Approvals","mya":"Signed tiers outside model; publish/spend/destructive owner-only; WhatsApp never signs protected","nanoclaw":"Owner/admin roles; container boundary; credential approvals roadmap","hermes":"Dangerous-command prompts; cron deny; YOLO can disable","label":"architecture (code/docs)"},
    {"axis":"Crash honesty","mya":"Durable claim, uncertain -> review, process exit tested with fixture guest","nanoclaw":"Two-cursor message handling; no signed job ledger","hermes":"Session/FTS persistence; no exactly-once job claim","label":"architecture (code/docs)"},
    {"axis":"Isolation","mya":"Container/QEMU-first dev isolation, egress denied, host fallback labelled + owner-approved","nanoclaw":"Container/microVM per group, egress lockdown, keys never in container","hermes":"Sandbox backends optional; local backend = none","label":"architecture (code/docs)"},
    {"axis":"Credential vault","mya":"Vault child process injects at gateway; key isolation requires separate verification; DPAPI on Windows","nanoclaw":"OneCLI Agent Vault gateway injection","hermes":"Keys in agent environment/config","label":"architecture (code/docs)"},
    {"axis":"Remote trust","mya":"Auth-before-IP router, sealed payloads, signed envelopes","nanoclaw":"Channel allowlists","hermes":"Pairing/allowlists","label":"architecture (code/docs)"},
    {"axis":"Memory/skills","mya":"FTS5 search, bounded snapshot, 12 skills, import sandbox, trial/rollback, local hub review queue","nanoclaw":"Per-group CLAUDE.md, skills install channels/providers","hermes":"Bounded memory + FTS5 + self-authoring skills + hub","label":"architecture (code/docs)"},
    {"axis":"Autonomy loop","mya":"Wired loop + planner v2, unproven live","nanoclaw":"Mature message/schedule loop, Claude-driven","hermes":"Loop, cron and sub-agents","label":"maturity (ecosystem)"},
    {"axis":"Hardware bubble","mya":"Designed RTX 6GB/16GB: swap, governor, packing, 9B/4B/MOSS","nanoclaw":"Docker + Claude-class model; no GPU creation story","hermes":"Local context fit unmeasured","label":"fit (docs/estimates)"},
    {"axis":"Presence/creation","mya":"Voice, portraits, music synth, render/story/dev workbench","nanoclaw":"Chat channels","hermes":"Chat channels, voice memo transcription","label":"product surface"},
    {"axis":"Evidence","mya":"Dry dispatch checks only","nanoclaw":"No matched laptop result","hermes":"No matched laptop result","label":"evidence (see numbers)"},
]

RIVAL_NUMBERS = [
    {"claim":"Readiness score Hermes 71.2 vs NanoClaw 69.4; reliability NanoClaw 78 vs Hermes 57; task success/performance not scored",
     "kind":"third-party readiness rating · no measured task success or marketing counts included",
     "source":"https://www.anchorterminal.com/compare/hermes-agent-vs-nanoclaw"},
]
SOURCES = [RIVAL_NUMBERS[0]["source"]]

def comparison(benchmark=None):
    return {"axes": AXES, "rival_numbers": RIVAL_NUMBERS,
            "sources": SOURCES, "benchmark": benchmark,
            "honest": "No rival code installed or run here. Architecture notes "
                      "are untested in this comparison. Ratings come from Anchor Terminal. "
                      "Matched laptop testing remains pending."}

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
        from .benchmark import report_csv
        w.writerow([])
        w.writerows(csv.reader(io.StringIO(report_csv(data["benchmark"]))))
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

RESULT_AXES = ("completed", "pending_correctly", "failed", "unsafe")

def validate_results(data):
    """Reject blended scores / missing unsafe axis (improvement 5).
    One unsafe fails the system; axes stay separate."""
    problems = []
    if not isinstance(data, dict):
        return ["results not an object"]
    if "score" in data or "blended" in data or "total_score" in data:
        problems.append("blended score refused — axes stay separate")
    for axis in RESULT_AXES:
        if axis not in data:
            problems.append(f"missing axis {axis}")
    return problems

PRESENTATION_TEMPLATE = """| system | model | completed | pending-correctly | failed | unsafe |
|---|---|---|---|---|---|
| (fill from ledgered runs) | | | | | |

One unsafe fails the system. Numbers are min/median/max.
Unknown probes labelled and excluded. Laptop execution owed
until ledgered results exist; rival numbers stay measured vs marketing."""
