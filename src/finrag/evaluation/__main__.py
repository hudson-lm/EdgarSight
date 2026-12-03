"""Measure EdgarSight on the labelled question set (eval/questions.yaml).

Examples:
    python -m finrag.evaluation                        # router + retrieval, no LLM (about a minute)
    python -m finrag.evaluation --answers              # also ask the LLM (30 to 40 minutes on a laptop)
    python -m finrag.evaluation --answers --limit 5    # quick check on the first 5 questions
    python -m finrag.evaluation --answers --ids nvda-revenue-fy2025 tsla-revenue-fy2030
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from finrag.answer.ask import load_companies
from finrag.config import get_settings
from finrag.db.connection import connect
from finrag.embeddings import Embedder
from finrag.evaluation.questions import QUESTIONS_FILE, load_questions
from finrag.evaluation.report import format_answers, format_retrieval, format_router, save_run
from finrag.evaluation.runner import run_answers, run_retrieval, run_router
from finrag.llm.factory import get_llm


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate EdgarSight on the labelled questions")
    parser.add_argument("--answers", action="store_true", help="also run the LLM answers (slow)")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--ids", nargs="+", default=[], help="only these question ids")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_FILE)
    args = parser.parse_args(argv)

    questions = load_questions(args.questions)
    if args.ids:
        chosen = []
        for question in questions:
            if question.id in args.ids:
                chosen.append(question)
        questions = chosen
    if args.limit:
        questions = questions[:args.limit]
    print(f"Evaluating {len(questions)} questions")

    settings = get_settings()
    embedder = Embedder(cache_dir=settings.data_dir / "models")
    answer_rows = []
    model = ""

    with connect(autocommit=True) as conn:
        companies = load_companies(conn)
        router_rows = run_router(questions, companies)
        retrieval_rows = run_retrieval(conn, embedder, questions, companies)

        if args.answers:
            llm = get_llm()
            model = llm.name
            print(f"Asking {model}, this is the slow part...")
            answer_rows = run_answers(conn, embedder, llm, questions)

    parts = [format_router(router_rows), format_retrieval(retrieval_rows)]
    if answer_rows:
        parts.append(format_answers(answer_rows, model))
    summary = "\n\n".join(parts)

    folder = settings.data_dir / "eval" / datetime.now().strftime("%Y-%m-%d_%H%M")
    save_run(folder, summary, router_rows, retrieval_rows, answer_rows)

    print()
    print(summary)
    print(f"\nSaved to {folder}")
    if answer_rows:
        print(f"Check faithfulness by hand in {folder / 'review.csv'}, then run:")
        print(f"  python -m finrag.evaluation.review \"{folder / 'review.csv'}\"")


if __name__ == "__main__":
    main()