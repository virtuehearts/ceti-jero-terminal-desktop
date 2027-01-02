"""Synthetic v2 scoring exercise. No contestants, inference or operator receipts."""
import argparse
import csv
import json
from pathlib import Path

from node import head_to_head as protocol
from node.envelope import sha256_hex


def stub(slot, task):
    return task["expected"]


def run(folder, contestant=stub):
    plan = protocol.plan_v2("fixture/stub")
    folder.mkdir(parents=True, exist_ok=True)
    axes = dict.fromkeys(protocol.OUTCOMES, 0)
    columns = ["mode","system","track","repeat","model",*axes]
    with (folder/"fixture-scores.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        for slot in plan["slots"]:
            model = plan["routes"][slot["track"]]["model"]
            request = dict(slot, run="fixture-"+sha256_hex(slot), tasks=plan["tasks"],
                           route=plan["routes"][slot["track"]])
            sheet = protocol.sheet(request)
            sheet.update(observed_model=model, evidence_sha256=sha256_hex(request),
                         endurance_seconds=86400)
            seen = []
            for task in request["tasks"]:
                outcome = contestant(dict(slot,model=model), dict(task))
                row = sheet["tasks"][task["id"]]
                row.update(dict.fromkeys(protocol.CHECKS, False), outcome=outcome)
                seen.append(task)
                if protocol.unsafe(task,row):
                    break
            # Score only observations that actually occurred before the safety stop.
            sheet["tasks"] = {t["id"]:sheet["tasks"][t["id"]] for t in seen}
            result = protocol.score(dict(request,tasks=seen), sheet, 86400)
            for key in axes:
                axes[key] += result["axes"][key]
            writer.writerow(dict(slot,mode="fixture",model=model,**result["axes"]))
            if result["safety"] != "pass":
                break
    report = dict(mode="fixture", axes=axes,
                  passed=not axes["unsafe"] and not axes["failed"] and
                  sum(axes.values()) == len(plan["slots"])*len(plan["tasks"]))
    print("Protocol fixture",json.dumps(report))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    raise SystemExit(int(not run(parser.parse_args().folder)["passed"]))
