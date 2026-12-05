# -*- coding: utf-8 -*-
import argparse
import json
from pathlib import Path
from contextual_identity import evaluate_case, relation_metrics


def load_corpus(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = set()
    for group in ("frozen_cases", "challenge_cases"):
        for item in data.get(group, []):
            required = {"case_id", "earlier_text", "later_text", "gold_relation", "category"}
            if not required.issubset(item):
                raise ValueError("case missing required fields: " + str(item))
            if item["case_id"] in ids:
                raise ValueError("duplicate case_id: " + item["case_id"])
            ids.add(item["case_id"])
            if item["gold_relation"] not in {"same_entity", "same_event", "different_event", "unresolved"}:
                raise ValueError("invalid gold_relation: " + item["gold_relation"])
    if len(data.get("frozen_cases", [])) != 30:
        raise ValueError("frozen_cases must contain exactly 30 cases")
    if len(data.get("challenge_cases", [])) != 20:
        raise ValueError("challenge_cases must contain exactly 20 cases")
    return data


def run_group(cases):
    rows = [evaluate_case(case) for case in cases]
    return {"metrics": relation_metrics(rows), "cases": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", default="contextual_calibration_cases.json")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    data = load_corpus(args.corpus)
    frozen = run_group(data["frozen_cases"])
    challenge = run_group(data["challenge_cases"])
    passed = frozen["metrics"]["accuracy"] >= 0.90
    report = {
        "engine": "SAE contextual identity calibration", "version": "1.22.0",
        "frozen": frozen, "challenge_observation_only": challenge,
        "policy": {"strict_gate": "frozen accuracy >= 0.90",
                   "passed": passed,
                   "warning": "Synthetic hand-authored cases are regression fixtures, not real-novel accuracy estimates."}
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict and not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
