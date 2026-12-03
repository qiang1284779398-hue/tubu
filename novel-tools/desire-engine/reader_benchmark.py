#!/usr/bin/env python3
"""Reader-pull benchmark: aggregate blinded human ratings; never score prose itself."""
import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

SCORES = (
    "continue_score", "desire_clarity", "scene_momentum",
    "payoff", "emotion", "character_interest", "repeat_drag",
)
REQUIRED_RATING = ("blind_id", "rater_id", *SCORES, "evidence")
REQUIRED_KEY = ("blind_id", "condition", "pair_id")


def read_csv(path, required):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [x for x in required if x not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(missing)}")
        return list(reader)


def load_inputs(ratings_path, key_path):
    ratings = read_csv(ratings_path, REQUIRED_RATING)
    key_rows = read_csv(key_path, REQUIRED_KEY)
    key = {}
    for row in key_rows:
        bid = row["blind_id"].strip()
        if not bid or bid in key:
            raise ValueError(f"key.csv: blank or duplicate blind_id: {bid!r}")
        condition, pair_id = row["condition"].strip(), row["pair_id"].strip()
        if not condition or not pair_id:
            raise ValueError(f"key.csv: condition and pair_id required for {bid}")
        key[bid] = {"condition": condition, "pair_id": pair_id}

    seen = set()
    cleaned = []
    for n, row in enumerate(ratings, 2):
        bid, rater = row["blind_id"].strip(), row["rater_id"].strip()
        if bid not in key:
            raise ValueError(f"ratings.csv row {n}: unknown blind_id {bid!r}")
        if not rater:
            raise ValueError(f"ratings.csv row {n}: rater_id is blank")
        identity = (bid, rater)
        if identity in seen:
            raise ValueError(f"duplicate rating for blind_id={bid}, rater_id={rater}")
        seen.add(identity)
        item = {"blind_id": bid, "rater_id": rater, **key[bid]}
        for field in SCORES:
            raw = row[field].strip()
            try:
                value = int(raw)
            except ValueError:
                raise ValueError(f"row {n}: {field} must be integer 1..10")
            if not 1 <= value <= 10:
                raise ValueError(f"row {n}: {field} outside 1..10")
            item[field] = value
        item["evidence"] = row["evidence"].strip()
        if not item["evidence"]:
            raise ValueError(f"row {n}: evidence is required; scores need a reader-observed reason")
        cleaned.append(item)
    if not cleaned:
        raise ValueError("ratings.csv contains no ratings")
    return cleaned


def summarize(rows):
    result = {"n_ratings": len(rows), "n_readers": len({r["rater_id"] for r in rows}),
              "n_samples": len({r["blind_id"] for r in rows}), "dimensions": {}}
    for field in SCORES:
        values = [r[field] for r in rows]
        result["dimensions"][field] = {
            "mean": round(statistics.mean(values), 3),
            "median": statistics.median(values),
            "min": min(values), "max": max(values),
        }
    if result["n_readers"] < 3:
        result["warning"] = "Fewer than 3 independent readers: treat results as exploratory."
    return result


def paired_comparison(rows):
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[(r["pair_id"], r["rater_id"])][r["condition"]].append(r)
    comparisons = {}
    conditions = sorted({r["condition"] for r in rows})
    if len(conditions) != 2:
        return {"available": False, "reason": "Paired comparison requires exactly two conditions."}
    left, right = conditions
    deltas = {field: [] for field in SCORES}
    complete = 0
    for pair in grouped.values():
        if left not in pair or right not in pair:
            continue
        complete += 1
        for field in SCORES:
            a = statistics.mean(x[field] for x in pair[left])
            b = statistics.mean(x[field] for x in pair[right])
            deltas[field].append(b - a)
    for field, values in deltas.items():
        if not values:
            comparisons[field] = {"n_pairs": 0}
            continue
        comparisons[field] = {
            "n_pairs": len(values),
            "mean_delta_right_minus_left": round(statistics.mean(values), 3),
            "right_wins": sum(x > 0 for x in values),
            "ties": sum(x == 0 for x in values),
            "left_wins": sum(x < 0 for x in values),
        }
    return {"available": True, "left_condition": left, "right_condition": right,
            "complete_pair_reader_units": complete, "dimensions": comparisons,
            "interpretation": "Descriptive only; not a significance test and not proof of causation."}


def build_report(rows):
    by_condition = defaultdict(list)
    for row in rows:
        by_condition[row["condition"]].append(row)
    return {
        "tool": "reader-pull-benchmark",
        "version": "0.1.0",
        "method": "blinded human ratings; standard-library descriptive statistics only",
        "overall": summarize(rows),
        "conditions": {name: summarize(group) for name, group in sorted(by_condition.items())},
        "paired_comparison": paired_comparison(rows),
        "limitations": [
            "This tool does not read or judge manuscript prose.",
            "Human ratings are evidence-bearing observations, not objective ground truth.",
            "Small samples, reader selection, genre mismatch, and rater dependence can distort results.",
            "Do not tune thresholds on the same samples used for final evaluation.",
            "Keep the condition key separate until blind ratings are locked.",
        ],
    }


def markdown(report):
    lines = ["# Reader-pull benchmark report", "",
             f"Ratings: {report['overall']['n_ratings']} | readers: {report['overall']['n_readers']} | samples: {report['overall']['n_samples']}", "",
             "| Condition | Ratings | Readers | Samples | Continue median | Momentum mean | Emotion mean | Repeat-drag mean |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, item in report["conditions"].items():
        d = item["dimensions"]
        lines.append(f"| {name} | {item['n_ratings']} | {item['n_readers']} | {item['n_samples']} | {d['continue_score']['median']} | {d['scene_momentum']['mean']} | {d['emotion']['mean']} | {d['repeat_drag']['mean']} |")
    pair = report["paired_comparison"]
    lines += ["", "## Paired comparison", ""]
    if pair["available"]:
        lines.append(f"Right: **{pair['right_condition']}** vs left: **{pair['left_condition']}**; paired reader/sample units: {pair['complete_pair_reader_units']}.")
        lines += ["", "| Dimension | Mean delta (right-left) | Right wins | Ties | Left wins |",
                  "|---|---:|---:|---:|---:|"]
        for field, item in pair["dimensions"].items():
            if item.get("n_pairs"):
                lines.append(f"| {field} | {item['mean_delta_right_minus_left']} | {item['right_wins']} | {item['ties']} | {item['left_wins']} |")
    else:
        lines.append(pair["reason"])
    lines += ["", "## Limitations", ""]
    lines.extend(f"- {x}" for x in report["limitations"])
    lines += ["", "This report is descriptive. It does not declare a novel or system 'good' by itself.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ratings", help="locked blind-ratings CSV")
    parser.add_argument("--key", required=True, help="condition mapping CSV; reveal only after ratings are locked")
    parser.add_argument("--json-out", default="reader-report.json")
    parser.add_argument("--md-out", default="reader-report.md")
    args = parser.parse_args(argv)
    try:
        rows = load_inputs(args.ratings, args.key)
        report = build_report(rows)
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        Path(args.md_out).write_text(markdown(report), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"OK: {len(rows)} ratings; report written to {args.json_out} and {args.md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
