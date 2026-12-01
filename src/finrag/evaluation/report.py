"""Turn evaluation rows into readable tables and save a run to disk."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from finrag.evaluation.runner import SETUPS, AnswerRow, RetrievalRow, RouterRow
from finrag.evaluation.scoring import mean, pass_rates

CHECK_LABELS = {
    "tickers": "Companies",
    "fiscal_years": "Fiscal years",
    "metrics": "Metrics",
    "all": "All three correct",
    "refused_correctly": "Refused when it should (refusal questions)",
    "answered": "Answered when it should (answerable questions)",
    "citations_valid": "Citations present and valid",
    "numbers_verified": "Every number found in the evidence",
    "facts_cited": "All facts cited (number questions)",
}


def fraction(passed: int, total: int) -> str:
    if total == 0:
        return "n/a"
    return f"{passed}/{total} ({passed / total:.0%})"


# ---------- router ----------

def format_router(rows: list[RouterRow]) -> str:
    rates_input = []
    for row in rows:
        checks = dict(row.checks)
        checks["all"] = all(row.checks.values())
        rates_input.append(checks)
    rates = pass_rates(rates_input)

    lines = [f"## Router ({len(rows)} questions)", "", "| Field | Correct |", "| --- | --- |"]
    for name in ["tickers", "fiscal_years", "metrics", "all"]:
        passed, total = rates[name]
        lines.append(f"| {CHECK_LABELS[name]} | {fraction(passed, total)} |")

    misses = []
    for row in rows:
        if not all(row.checks.values()):
            misses.append(f"- {row.id}: expected `{row.expected}`, got `{row.got}`")
    if misses:
        lines += ["", "Misses:"] + misses
    return "\n".join(lines)


# ---------- retrieval ----------

def format_retrieval(rows: list[RetrievalRow]) -> str:
    question_ids = set()
    for row in rows:
        question_ids.add(row.id)

    lines = [
        f"## Retrieval ({len(question_ids)} labelled questions, top 6 sources)",
        "",
        "| Setup | Hit@6 | MRR | Precision@6 |",
        "| --- | --- | --- | --- |",
    ]
    for setup in SETUPS:
        hits = []
        ranks = []
        precisions = []
        for row in rows:
            if row.setup == setup:
                hits.append(row.hit)
                ranks.append(row.reciprocal_rank)
                precisions.append(row.precision)
        if not hits:
            continue
        lines.append(f"| {setup} | {mean(hits):.2f} | {mean(ranks):.2f} | {mean(precisions):.2f} |")

    misses = []
    for row in rows:
        if row.setup == SETUPS[-1] and row.hit == 0:
            misses.append(f"- {row.id}")
    if misses:
        lines += ["", f"No relevant source in the top 6 with {SETUPS[-1]}:"] + misses
    return "\n".join(lines)


# ---------- answers ----------

def format_answers(rows: list[AnswerRow], model: str) -> str:
    check_rows = []
    seconds = []
    for row in rows:
        if not row.error:
            check_rows.append(row.checks)
            seconds.append(row.seconds)
    rates = pass_rates(check_rows)

    lines = [f"## Answers ({len(rows)} questions, {model})", "", "| Check | Passed |", "| --- | --- |"]
    for name in ["refused_correctly", "answered", "citations_valid", "numbers_verified", "facts_cited"]:
        if name in rates:
            passed, total = rates[name]
            lines.append(f"| {CHECK_LABELS[name]} | {fraction(passed, total)} |")
    lines += ["", f"Average time: {mean(seconds):.0f} seconds per question"]

    problems = []
    for row in rows:
        if row.error:
            problems.append(f"- {row.id}: LLM error: {row.error}")
            continue
        failed = []
        for name, result in row.checks.items():
            if result is False:
                failed.append(name)
        if failed:
            problems.append(f"- {row.id}: failed {', '.join(failed)}")
    if problems:
        lines += ["", "Problems:"] + problems
    return "\n".join(lines)


# ---------- saving ----------

def save_review_sheet(path: Path, rows: list[AnswerRow]) -> None:
    """A sheet for checking faithfulness by hand: fill the "faithful" column with y or n."""
    # utf-8-sig so Excel shows the text correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "kind", "question", "answer", "sources", "faithful", "notes"])
        for row in rows:
            if row.error or not row.checks.get("answered"):
                continue   # only real answers need a faithfulness check
            writer.writerow([row.id, row.kind, row.question, row.text, "\n".join(row.sources), "", ""])


def save_run(
    folder: Path,
    summary: str,
    router_rows: list[RouterRow],
    retrieval_rows: list[RetrievalRow],
    answer_rows: list[AnswerRow],
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.md").write_text(summary + "\n", encoding="utf-8")

    results = {"router": [], "retrieval": [], "answers": []}
    for row in router_rows:
        results["router"].append(asdict(row))
    for row in retrieval_rows:
        results["retrieval"].append(asdict(row))
    for row in answer_rows:
        results["answers"].append(asdict(row))
    with open(folder / "results.json", "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)

    if answer_rows:
        save_review_sheet(folder / "review.csv", answer_rows)