#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Calibrate SAE's cross-expression semantic pair matcher on labelled examples.

Gold labels concern pair-level clue/meaning linkage, not literary quality.
The default backend is the deterministic concept bridge. A local embedding
model is used only when explicitly supplied and already present on disk.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

from semantic_support import semantic_pair_match


DEFAULT_CORPUS = Path(__file__).with_name("semantic_calibration_cases.json")


def _metrics(rows):
    tp = sum(r["result"] == "TP" for r in rows)
    fp = sum(r["result"] == "FP" for r in rows)
    fn = sum(r["result"] == "FN" for r in rows)
    tn = sum(r["result"] == "TN" for r in rows)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "count": len(rows),
        "confusion": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "specificity": round(specificity, 4),
            "f1": round(f1, 4),
        },
    }


def validate_corpus(corpus):
    if not isinstance(corpus, dict):
        raise ValueError("corpus root must be an object")
    ids = set()
    for group in ("frozen_cases", "challenge_cases"):
        cases = corpus.get(group, [])
        if not isinstance(cases, list):
            raise ValueError(group + " must be a list")
        for case in cases:
            required = ("case_id", "earlier_text", "later_text", "gold_match", "category")
            missing = [key for key in required if key not in case]
            if missing:
                raise ValueError(f"{group} case missing fields: {missing}")
            if case["case_id"] in ids:
                raise ValueError("duplicate case_id: " + str(case["case_id"]))
            ids.add(case["case_id"])
            if not isinstance(case["gold_match"], bool):
                raise ValueError("gold_match must be boolean: " + str(case["case_id"]))
            if not str(case["earlier_text"]).strip() or not str(case["later_text"]).strip():
                raise ValueError("empty pair text: " + str(case["case_id"]))
    if not corpus.get("frozen_cases"):
        raise ValueError("frozen_cases must not be empty")


def score_group(cases):
    rows = []
    for case in cases:
        prediction = semantic_pair_match(case["earlier_text"], case["later_text"])
        predicted = bool(prediction.get("matched"))
        gold = case["gold_match"]
        result = "TP" if predicted and gold else "FP" if predicted else "FN" if gold else "TN"
        rows.append({
            "case_id": case["case_id"],
            "category": case["category"],
            "gold_match": gold,
            "predicted_match": predicted,
            "result": result,
            "backend": prediction.get("backend"),
            "match_basis": prediction.get("match_basis"),
            "similarity": prediction.get("similarity"),
            "threshold": prediction.get("threshold"),
            "shared_concepts": prediction.get("shared_concepts", []),
            "earlier_text": case["earlier_text"],
            "later_text": case["later_text"],
            "notes": case.get("notes", ""),
        })
    by_category = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row)
    return {
        **_metrics(rows),
        "by_category": {name: _metrics(group) for name, group in sorted(by_category.items())},
        "rows": rows,
    }


def run_corpus(corpus, min_precision=0.60, max_false_positives=8):
    validate_corpus(corpus)
    frozen = score_group(corpus.get("frozen_cases", []))
    challenge = score_group(corpus.get("challenge_cases", []))
    backend_names = sorted({r["backend"] for r in frozen["rows"]})
    fp = frozen["confusion"]["FP"]
    strict_pass = (
        frozen["metrics"]["precision"] >= min_precision
        and fp <= max_false_positives
    )
    return {
        "corpus_version": corpus.get("corpus_version", "unknown"),
        "backend": backend_names,
        "frozen_regression_gate": frozen,
        "challenge_observation_only": challenge,
        "strict_policy": {
            "minimum_precision": min_precision,
            "maximum_false_positives": max_false_positives,
            "actual_false_positives": fp,
            "passed": strict_pass,
            "note": "Recall/F1 are reported but not hard-gated; do not inflate recall by accepting broad false matches.",
        },
        "warning": (
            "This is a synthetic, manually authored pair benchmark, not an "
            "independent blind-reviewed corpus and not a real-novel accuracy estimate. "
            "Similarity or a concept match is only a candidate, never proof of a planted clue."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    parser.add_argument("--model-path", help="Optional local Sentence-Transformers model directory; no download")
    parser.add_argument("--min-precision", type=float, default=0.60)
    parser.add_argument("--max-fp", type=int, default=8)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--output", help="Optional JSON report path")
    args = parser.parse_args()
    if args.model_path:
        if not Path(args.model_path).exists():
            parser.error("--model-path must point to an existing local directory")
        os.environ["SAE_SEMANTIC_MODEL"] = args.model_path
    corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
    report = run_corpus(corpus, args.min_precision, args.max_fp)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        Path(args.output).write_text(rendered + "\\n", encoding="utf-8")
    return 1 if args.strict and not report["strict_policy"]["passed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
