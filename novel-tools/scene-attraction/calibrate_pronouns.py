# -*- coding: utf-8 -*-
import argparse
import json
from pathlib import Path
from contextual_identity import resolve_local_pronoun_antecedent

RESOLVED = "RESOLVED_UNIQUE_LOCAL_ANTECEDENT"


def load_cases(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if len(data.get("frozen_cases", [])) != 20:
        raise ValueError("frozen_cases must contain exactly 20 cases")
    if len(data.get("challenge_cases", [])) != 10:
        raise ValueError("challenge_cases must contain exactly 10 cases")
    seen = set()
    for group in ("frozen_cases", "challenge_cases"):
        for case in data[group]:
            if case["case_id"] in seen:
                raise ValueError("duplicate case_id: " + case["case_id"])
            seen.add(case["case_id"])
            if case["gold_status"] not in {
                "RESOLVED_UNIQUE_LOCAL_ANTECEDENT",
                "UNRESOLVED_MULTIPLE_ANTECEDENTS",
                "UNRESOLVED_NO_EXPLICIT_ANTECEDENT",
                "UNRESOLVED_TOO_DISTANT",
            }:
                raise ValueError("invalid gold_status: " + case["gold_status"])
    return data


def score(cases):
    rows = []
    tp = fp = fn = tn = 0
    for case in cases:
        result = resolve_local_pronoun_antecedent(
            case["earlier_text"], case["later_text"])
        predicted = result["status"] == RESOLVED
        gold = case["gold_status"] == RESOLVED
        if predicted and gold:
            tp += 1
        elif predicted and not gold:
            fp += 1
        elif not predicted and gold:
            fn += 1
        else:
            tn += 1
        rows.append({
            "case_id": case["case_id"], "category": case["category"],
            "gold_status": case["gold_status"],
            "predicted_status": result["status"],
            "correct": result["status"] == case["gold_status"],
            "candidates": result["candidates"],
            "selected": result["selected"],
            "nearest_mention": result["nearest_mention"],
            "distance_chars": result["distance_chars"],
            "evidence_window": result["evidence_window"],
        })
    total = len(rows)
    return {
        "count": total, "accuracy": round((tp + tn) / total, 4) if total else 0,
        "resolved_precision": round(tp / (tp + fp), 4) if tp + fp else 0,
        "resolved_recall": round(tp / (tp + fn), 4) if tp + fn else 0,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", default="pronoun_calibration_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = load_cases(args.corpus)
    frozen = score(data["frozen_cases"])
    challenge = score(data["challenge_cases"])
    passed = frozen["accuracy"] >= 0.90 and frozen["resolved_precision"] >= 0.95
    report = {
        "engine": "SAE local pronoun antecedent calibration",
        "version": "1.22.0",
        "frozen": frozen,
        "challenge_observation_only": challenge,
        "policy": {
            "strict_gate": "frozen accuracy >= 0.90 and resolved precision >= 0.95",
            "passed": passed,
            "warning": "Hand-authored synthetic fixtures are regression tests, not real-novel coreference accuracy.",
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict and not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
