# -*- coding: utf-8 -*-
"""Calibration for explicit stable identity attribute conflict candidates."""
import argparse
import json
from pathlib import Path
from identity_conflicts import audit_identity_attribute_conflicts


def evaluate(cases):
    rows = []
    for case in cases:
        result = audit_identity_attribute_conflicts(case["text"])
        statuses = [row["status"] for row in result["comparisons"]]
        predicted = ("IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE"
                     if "IDENTITY_ATTRIBUTE_CONFLICT_CANDIDATE" in statuses
                     else "CONSISTENT_STABLE_ATTRIBUTE"
                     if "CONSISTENT_STABLE_ATTRIBUTE" in statuses
                     else "NO_COMPARABLE_IDENTITY_ATTRIBUTE")
        rows.append({"case_id": case["case_id"], "gold": case["gold"],
                     "predicted": predicted, "correct": predicted == case["gold"],
                     "auto_identity_decision": any(x["auto_identity_decision"] for x in result["comparisons"]),
                     "auto_merge": any(x["auto_merge"] for x in result["comparisons"])})
    return rows


def metrics(rows):
    total = len(rows)
    return {"count": total, "correct": sum(x["correct"] for x in rows),
            "accuracy": round(sum(x["correct"] for x in rows) / total, 4) if total else 0.0,
            "auto_identity_decision_count": sum(x["auto_identity_decision"] for x in rows),
            "auto_merge_count": sum(x["auto_merge"] for x in rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="identity_attribute_calibration_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    frozen, challenge = evaluate(data["frozen_cases"]), evaluate(data["challenge_cases"])
    report = {"version": data.get("version"), "frozen": metrics(frozen),
              "challenge": metrics(challenge), "frozen_cases": frozen,
              "challenge_cases": challenge,
              "warning": "Synthetic labelled cases are regression checks, not real-novel accuracy."}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict:
        if report["frozen"]["accuracy"] < 0.90:
            raise SystemExit("identity attribute frozen accuracy below 90%")
        if report["frozen"]["auto_identity_decision_count"] or report["frozen"]["auto_merge_count"]:
            raise SystemExit("identity audit must never auto-decide or auto-merge")


if __name__ == "__main__":
    main()
