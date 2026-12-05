# -*- coding: utf-8 -*-
"""Audit event-role pronoun constraints using labelled synthetic cases (stdlib only)."""
import argparse
import json
from pathlib import Path

from contextual_identity import resolve_local_pronoun_antecedent

LABELS = (
    "resolved_unique",
    "unresolved_ambiguous",
    "unresolved_no_role_evidence",
    "unresolved_role_conflict",
)


def role_label(result):
    status = result["status"]
    if status in ("RESOLVED_UNIQUE_LOCAL_ANTECEDENT", "RESOLVED_BY_EXPLICIT_EVENT_ROLE"):
        return "resolved_unique"
    if status == "UNRESOLVED_ROLE_CONFLICT":
        return "unresolved_role_conflict"
    if len(result.get("candidates", [])) > 1:
        return "unresolved_ambiguous"
    return "unresolved_no_role_evidence"


def load_cases(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data


def evaluate(cases):
    rows = []
    for case in cases:
        result = resolve_local_pronoun_antecedent(case["earlier_text"], case["later_text"])
        predicted = role_label(result)
        rows.append({
            "case_id": case["case_id"],
            "gold": case["gold"],
            "predicted": predicted,
            "correct": predicted == case["gold"],
            "status": result["status"],
            "event_roles": result.get("event_roles", []),
            "role_cue": result.get("pronoun_role_cue"),
            "selected": result.get("selected"),
        })
    return rows


def metrics(rows):
    matrix = {gold: {pred: 0 for pred in LABELS} for gold in LABELS}
    for row in rows:
        matrix[row["gold"]][row["predicted"]] += 1
    total = len(rows)
    correct = sum(matrix[label][label] for label in LABELS)
    tp = matrix["resolved_unique"]["resolved_unique"]
    fp = sum(matrix[label]["resolved_unique"] for label in LABELS if label != "resolved_unique")
    return {
        "count": total,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "resolved_precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "confusion_matrix": matrix,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="event_role_calibration_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = load_cases(args.cases)
    frozen = evaluate(data["frozen_cases"])
    challenge = evaluate(data["challenge_cases"])
    report = {
        "version": data.get("version"),
        "frozen": metrics(frozen),
        "challenge": metrics(challenge),
        "frozen_cases": frozen,
        "challenge_cases": challenge,
        "warning": "Synthetic labelled regression cases are not an estimate of accuracy on real novels.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict:
        if report["frozen"]["accuracy"] < 0.90:
            raise SystemExit("event-role frozen accuracy below 90%")
        if report["frozen"]["resolved_precision"] < 0.95:
            raise SystemExit("event-role resolved precision below 95%")


if __name__ == "__main__":
    main()
