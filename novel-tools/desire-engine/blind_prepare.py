#!/usr/bin/env python3
"""Prepare anonymous manuscript files and a separate condition key for blind reading."""
import argparse
import csv
import secrets
import shutil
import sys
from collections import defaultdict
from pathlib import Path

REQUIRED = ("sample_id", "condition", "pair_id", "manuscript_path")


def read_manifest(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [x for x in REQUIRED if x not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("manifest missing columns: " + ", ".join(missing))
        rows = list(reader)
    if not rows:
        raise ValueError("manifest has no samples")
    seen = set()
    pairs = defaultdict(list)
    for n, row in enumerate(rows, 2):
        for key in REQUIRED:
            row[key] = (row[key] or "").strip()
            if not row[key]:
                raise ValueError(f"manifest row {n}: {key} is blank")
        if row["sample_id"] in seen:
            raise ValueError(f"duplicate sample_id: {row['sample_id']}")
        seen.add(row["sample_id"])
        source = Path(row["manuscript_path"])
        if not source.is_file():
            raise ValueError(f"manuscript file not found at row {n}: {source}")
        pairs[row["pair_id"]].append(row)
    for pair_id, group in pairs.items():
        conditions = [x["condition"] for x in group]
        if len(group) != 2 or len(set(conditions)) != 2:
            raise ValueError(
                f"pair_id {pair_id!r} must contain exactly two samples from two different conditions"
            )
    return rows


def prepare(manifest_path, blind_dir, key_path):
    rows = read_manifest(manifest_path)
    blind_dir, key_path = Path(blind_dir), Path(key_path)
    if blind_dir.exists():
        raise ValueError(f"blind output directory already exists: {blind_dir}")
    if key_path.exists():
        raise ValueError(f"condition key already exists: {key_path}")
    blind_dir.mkdir(parents=True)
    used = set()
    key_rows = []
    try:
        for row in rows:
            blind_id = secrets.token_hex(3).upper()
            while blind_id in used:
                blind_id = secrets.token_hex(3).upper()
            used.add(blind_id)
            suffix = Path(row["manuscript_path"]).suffix.lower() or ".txt"
            target = blind_dir / f"{blind_id}{suffix}"
            shutil.copyfile(row["manuscript_path"], target)
            key_rows.append({
                "blind_id": blind_id,
                "sample_id": row["sample_id"],
                "condition": row["condition"],
                "pair_id": row["pair_id"],
                "blinded_filename": target.name,
            })
        with key_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=("blind_id", "sample_id", "condition", "pair_id", "blinded_filename")
            )
            writer.writeheader()
            writer.writerows(key_rows)
    except Exception:
        shutil.rmtree(blind_dir, ignore_errors=True)
        if key_path.exists():
            key_path.unlink()
        raise
    return len(key_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="CSV with sample_id,condition,pair_id,manuscript_path")
    parser.add_argument("--blind-dir", default="blind-samples")
    parser.add_argument("--key-out", default="condition-key.csv")
    args = parser.parse_args(argv)
    try:
        count = prepare(args.manifest, args.blind_dir, args.key_out)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"OK: prepared {count} anonymous samples in {args.blind_dir}")
    print(f"KEEP PRIVATE until ratings are locked: {args.key_out}")
    print("Give evaluators only the blind-samples directory, never the manifest or condition key.")
    print("Check manuscript contents manually for names, version labels, and other identity clues.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
