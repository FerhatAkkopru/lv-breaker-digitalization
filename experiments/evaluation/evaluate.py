"""Score the OCR engines against the ground truth labels.

For every engine in data/experiments/<run>/ this script:
  1. runs the field extraction rules (extract.py) on its results.json,
  2. compares every extracted field with data/labels/circuit_breaker.csv,
  3. prints a summary table and writes the details to data/experiments/<run>/evaluation_details.csv.

Outcome of a field, per photo:
  correct : ground truth exists and the extracted value matches it
  wrong   : ground truth exists but the extracted value is different
  missed  : ground truth exists but nothing was extracted
  extra   : no ground truth (a person could not read it) but a value was extracted -> not scored

Usage (from experiments/evaluation):
    uv run python evaluate.py
    uv run python evaluate.py --run run_01
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from extract import FIELDS, extract_all

REPO_ROOT = Path(__file__).resolve().parents[2]
LABELS_PATH = REPO_ROOT / "data" / "labels" / "circuit_breaker.csv"
EXPERIMENTS_DIR = REPO_ROOT / "data" / "experiments"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Score OCR engines against the ground truth.")
    parser.add_argument("--run", default="run_01", help="Name of the experiment run")
    return parser.parse_args()


def load_labels() -> dict[str, dict[str, str]]:
    labels = {}
    with LABELS_PATH.open(encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            # A row with too few commas gets None for the missing columns: fail loudly instead of guessing.
            missing = [name for name, value in row.items() if value is None]
            if missing:
                raise ValueError(
                    f"{LABELS_PATH.name} line {reader.line_num} ({row['file']}) is missing columns: {', '.join(missing)}"
                )
            labels[row["file"]] = row
    return labels


def outcome(expected: str, extracted: str | None) -> str:
    if not expected:
        return "extra" if extracted else "none"
    if extracted is None:
        return "missed"
    return "correct" if extracted == expected else "wrong"


def evaluate_engine(engine_dir: Path, labels: dict[str, dict[str, str]]) -> list[dict]:
    results = json.loads((engine_dir / "results.json").read_text(encoding="utf-8"))
    rows = []
    for item in results:
        label = labels.get(item["file"])
        if label is None:
            continue  # photo is not part of the labelled set (e.g. a removed duplicate)

        extracted = extract_all(item["lines"])
        for field in FIELDS:
            extraction = extracted[field]
            expected = label[field].strip()
            rows.append(
                {
                    "engine": item["engine"],
                    "file": item["file"],
                    "field": field,
                    "expected": expected,
                    "extracted": extraction.value if extraction else "",
                    "outcome": outcome(expected, extraction.value if extraction else None),
                    "score": extraction.score if extraction else "",
                    "corrected": extraction.corrected if extraction else "",
                    "raw": extraction.raw if extraction else "",
                    "duration_s": item["duration_s"],
                }
            )
    return rows


def print_summary(engine: str, rows: list[dict]) -> None:
    print(f"\n=== {engine} ===")
    print(f"{'field':<14}{'correct':>9}{'wrong':>7}{'missed':>8}{'extra':>7}   accuracy")

    total = Counter()
    for field in FIELDS:
        counts = Counter(row["outcome"] for row in rows if row["field"] == field)
        total.update(counts)
        scored = counts["correct"] + counts["wrong"] + counts["missed"]
        accuracy = f"{counts['correct']}/{scored}" if scored else "-"
        print(f"{field:<14}{counts['correct']:>9}{counts['wrong']:>7}{counts['missed']:>8}{counts['extra']:>7}   {accuracy}")

    scored = total["correct"] + total["wrong"] + total["missed"]
    print(f"{'TOTAL':<14}{total['correct']:>9}{total['wrong']:>7}{total['missed']:>8}{total['extra']:>7}   "
          f"{total['correct']}/{scored}")

    corrected_correct = sum(1 for row in rows if row["outcome"] == "correct" and row["corrected"] is True)
    print(f"correct values that needed character fixes: {corrected_correct}")

    correct_scores = [row["score"] for row in rows if row["outcome"] == "correct"]
    wrong_scores = [row["score"] for row in rows if row["outcome"] == "wrong"]
    if correct_scores:
        print(f"confidence of correct values: min {min(correct_scores):.3f}, mean {mean(correct_scores):.3f}")
    if wrong_scores:
        print(f"confidence of wrong values:   max {max(wrong_scores):.3f}")

    durations = {row["file"]: row["duration_s"] for row in rows}
    print(f"mean time per photo: {mean(durations.values()):.2f}s")


def main() -> None:
    args = parse_args()
    run_dir = EXPERIMENTS_DIR / args.run
    labels = load_labels()

    all_rows = []
    for engine_dir in sorted(p for p in run_dir.iterdir() if (p / "results.json").exists()):
        rows = evaluate_engine(engine_dir, labels)
        print_summary(engine_dir.name, rows)
        all_rows.extend(rows)

    details_path = run_dir / "evaluation_details.csv"
    with details_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\nDetails saved to {details_path}")


if __name__ == "__main__":
    main()
