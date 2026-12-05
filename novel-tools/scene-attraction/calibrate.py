#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run SAE's frozen regression gate and exploratory challenge benchmark."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scene_attraction import (
    state_change_evidence,
    state_delta_fingerprint,
    state_delta_repeat_candidates,
    normalized_state_delta_repeat_candidates,
)


def make_scene(scene_id: str, quote: str) -> dict:
    changes = state_change_evidence([quote])
    scene = {
        "scene_id": scene_id,
        "characters": 400,
        "excerpt": quote,
        "state_changes": changes,
        "state_change_followthrough": {},
    }
    scene["state_delta_fingerprint"] = state_delta_fingerprint(scene)
    return scene


def score_cases(cases: list[dict], detector=state_delta_repeat_candidates) -> dict:
    rows = []
    tp = fp = fn = tn = 0
    for case in cases:
        left = make_scene(case["id"] + "_A", case["left"])
        middle = {
            "scene_id": case["id"] + "_M",
            "characters": 400,
            "excerpt": "无关的过场：雨水落在空荡的站台。",
            "state_changes": {},
            "state_change_followthrough": {},
            "state_delta_fingerprint": {
                "dimensions": [], "entries": [],
                "corroborated_dimensions": [],
                "interpretation": "lexical_state_delta_candidate_not_semantic_meaning",
            },
        }
        right = make_scene(case["id"] + "_B", case["right"])
        predicted = bool(detector([left, middle, right]))
        expected = bool(case["expected_repeat"])
        if predicted and expected:
            tp += 1
        elif predicted and not expected:
            fp += 1
        elif not predicted and expected:
            fn += 1
        else:
            tn += 1
        rows.append({
            "id": case["id"],
            "expected_repeat": expected,
            "predicted_repeat": predicted,
            "result": "TP" if predicted and expected else
                      "FP" if predicted else
                      "FN" if expected else "TN",
            "rationale": case["rationale"],
        })

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    return {
        "cases": len(rows),
        "confusion": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
        "metrics": {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "specificity": round(specificity, 3),
        },
        "rows": rows,
    }


def run_corpus(corpus: dict) -> dict:
    frozen = corpus.get("cases", [])
    exploratory = corpus.get("challenge_cases", [])
    gate = score_cases(frozen)
    challenge = score_cases(exploratory)
    normalized_gate = score_cases(frozen, normalized_state_delta_repeat_candidates)
    normalized_challenge = score_cases(
        exploratory, normalized_state_delta_repeat_candidates
    )
    return {
        "corpus_version": corpus.get("corpus_version", "unknown"),
        "lexical_detector": {
            "frozen_regression_gate": gate,
            "exploratory_challenge_set": challenge,
        },
        "normalized_rule_detector_experimental": {
            "frozen_regression_gate": normalized_gate,
            "exploratory_challenge_set": normalized_challenge,
        },
        "strict_gate_errors": (
            gate["confusion"]["FP"] + gate["confusion"]["FN"]
        ),
        "warning": (
            "Synthetic labelled cases are diagnostic fixtures, not an estimate "
            "of real-novel accuracy. Challenge-set errors are reported but do "
            "not fail the frozen regression gate."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus",
        default=str(Path(__file__).with_name("calibration_cases.json")),
        help="Path to the labelled JSON corpus",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Exit nonzero when any frozen regression-gate case is misclassified",
    )
    args = parser.parse_args()
    corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
    report = run_corpus(corpus)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if args.strict and report["strict_gate_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
