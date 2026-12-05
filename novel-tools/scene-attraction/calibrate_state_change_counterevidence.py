# -*- coding: utf-8 -*-
"""Calibration for within-scene state-change counterevidence candidates."""
import argparse
import json
from pathlib import Path
from state_change_counterevidence import audit_state_change_counterevidence


def evaluate(cases):
    rows = []
    for case in cases:
        paragraphs = case["paragraphs"]
        dimension = case["dimension"]
        result = audit_state_change_counterevidence(
            paragraphs,
            {dimension: [{"paragraph": 1, "trigger": case.get("original_trigger", ""),
                          "quote": paragraphs[0]}]},
        )
        predicted = ("COUNTEREVIDENCE_CANDIDATE" if result["candidate_count"]
                     else "NO_COUNTEREVIDENCE_DETECTED")
        rows.append({"case_id": case["case_id"], "gold": case["gold"],
                     "predicted": predicted, "correct": predicted == case["gold"],
                     "auto_invalidate_count": sum(x["auto_invalidate"] for x in result["candidates"]),
                     "auto_status_change_count": sum(x["auto_scene_status_change"] for x in result["candidates"])})
    return rows


def metrics(rows):
    total = len(rows)
    correct = sum(x["correct"] for x in rows)
    return {"count": total, "correct": correct,
            "accuracy": round(correct / total, 4) if total else 0.0,
            "auto_invalidate_count": sum(x["auto_invalidate_count"] for x in rows),
            "auto_status_change_count": sum(x["auto_status_change_count"] for x in rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="state_change_counterevidence_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    frozen, challenge = evaluate(data["frozen_cases"]), evaluate(data["challenge_cases"])
    report = {"version": data.get("version"), "frozen": metrics(frozen),
              "challenge": metrics(challenge), "frozen_cases": frozen,
              "challenge_cases": challenge,
              "warning": "Synthetic regression cases are not real-novel accuracy estimates."}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict:
        if report["frozen"]["accuracy"] < 0.90:
            raise SystemExit("counterevidence frozen accuracy below 90%")
        if report["frozen"]["auto_invalidate_count"] or report["frozen"]["auto_status_change_count"]:
            raise SystemExit("counterevidence audit must never auto-invalidate or change scene status")


if __name__ == "__main__":
    main()
