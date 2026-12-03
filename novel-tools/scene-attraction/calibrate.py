#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the labelled seed benchmark for SAE state-delta repeat screening."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scene_attraction import (
    state_change_evidence,
    state_delta_fingerprint,
    state_delta_repeat_candidates,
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


def run_corpus(corpus: dict) -> dict:
    rows = []
    tp = fp = fn = tn = 0
    for case in corpus["cases"]:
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
        predicted = bool(state_delta_repeat_candidates([left, middle, right]))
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
        "corpus_version": corpus.get("corpus_version", "unknown"),
        "cases": len(rows),
        "confusion": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
        "metrics": {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "specificity": round(specificity, 3),
        },
        "rows": rows,
        "warning": "Small synthetic seed benchmark; not a representative estimate of real-novel performance.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus",
        default=str(Path(__file__).with_name("calibration_cases.json")),
        help="Path to the labelled JSON corpus",
    )
    parser.add_argument("--strict", action="store_true",
                        help="Exit nonzero when any labelled case is misclassified")
    args = parser.parse_args()
    corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
    report = run_corpus(corpus)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    errors = report["confusion"]["FP"] + report["confusion"]["FN"]
    return 1 if args.strict and errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
