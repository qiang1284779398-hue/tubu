# -*- coding: utf-8 -*-
"""Audit cross-paragraph identity continuity (stdlib only)."""
import argparse
import json
from pathlib import Path

from contextual_identity import audit_cross_paragraph_identity_stability


def evaluate(cases):
    rows = []
    for case in cases:
        result = audit_cross_paragraph_identity_stability(case["text"])
        statuses = [row["status"] for row in result["boundaries"]]
        predicted = statuses[-1] if statuses else "NO_CROSS_PARAGRAPH_IDENTITY_EVIDENCE"
        rows.append({
            "case_id": case["case_id"],
            "gold": case["gold"],
            "predicted": predicted,
            "correct": predicted == case["gold"],
            "boundary_statuses": statuses,
            "auto_merged": any(row["auto_merged"] for row in result["boundaries"]),
        })
    return rows


def metrics(rows):
    total = len(rows)
    correct = sum(row["correct"] for row in rows)
    return {
        "count": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "auto_merge_count": sum(row["auto_merged"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="cross_paragraph_calibration_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    frozen = evaluate(data["frozen_cases"])
    challenge = evaluate(data["challenge_cases"])
    report = {
        "version": data.get("version"),
        "frozen": metrics(frozen),
        "challenge": metrics(challenge),
        "frozen_cases": frozen,
        "challenge_cases": challenge,
        "warning": "Synthetic labelled cases are regression checks, not an estimate of real-novel accuracy.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict:
        if report["frozen"]["accuracy"] < 0.90:
            raise SystemExit("cross-paragraph frozen accuracy below 90%")
        if report["frozen"]["auto_merge_count"] != 0:
            raise SystemExit("cross-paragraph audit must never auto-merge identities")


if __name__ == "__main__":
    main()
