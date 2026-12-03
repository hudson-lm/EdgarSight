"""Score the faithfulness sheet you filled in by hand (review.csv from an answers run).

For each answer, open its sources and write y in the "faithful" column if every
claim is supported, or n if anything is not (for example "expects to ship"
turned into "shipped"). Leave it blank to skip.

    python -m finrag.evaluation.review data/eval/2026-12-01_1600/review.csv
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from pathlib import Path

YES = {"y", "yes"}
NO = {"n", "no"}


@dataclass
class ReviewResult:
    faithful: int = 0
    checked: int = 0
    unfaithful: list[str] = field(default_factory=list)   # "id: notes"
    skipped: int = 0


def read_review(path: Path) -> ReviewResult:
    result = ReviewResult()
    with open(path, newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            mark = row.get("faithful", "").strip().lower()
            if mark in YES:
                result.faithful += 1
                result.checked += 1
            elif mark in NO:
                result.checked += 1
                result.unfaithful.append(f"{row['id']}: {row.get('notes', '').strip()}")
            else:
                result.skipped += 1
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score a hand-checked faithfulness sheet")
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    result = read_review(args.path)
    if result.checked == 0:
        print("No answers marked yet. Fill the 'faithful' column with y or n.")
        return

    print(f"Faithful: {result.faithful}/{result.checked} ({result.faithful / result.checked:.0%})")
    if result.skipped:
        print(f"Not checked: {result.skipped}")
    for line in result.unfaithful:
        print(f"  not faithful: {line}")


if __name__ == "__main__":
    main()