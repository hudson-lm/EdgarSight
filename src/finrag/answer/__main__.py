"""Ask a question and get an answer with citations.

Examples:
    python -m finrag.answer "What supply chain risks does Apple describe?" --tickers AAPL
    python -m finrag.answer "How does NVIDIA describe export restrictions to China?" --tickers NVDA --form 10-K
    python -m finrag.answer "What was NVIDIA's revenue growth in FY2025, and what drove it?"
"""
from __future__ import annotations

import argparse
import textwrap
from datetime import date

from finrag.answer.ask import ask
from finrag.config import get_settings
from finrag.db.connection import connect
from finrag.embeddings import Embedder
from finrag.llm.base import LLMError
from finrag.llm.factory import get_llm
from finrag.search.filters import SearchFilters


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Answer a question from SEC filings, with citations")
    parser.add_argument("question")
    parser.add_argument("--tickers", nargs="+", default=[])
    parser.add_argument("--form", nargs="+", default=[], dest="forms")
    parser.add_argument("--section", nargs="+", default=[], dest="sections")
    parser.add_argument("--since", type=date.fromisoformat)
    parser.add_argument("--until", type=date.fromisoformat)
    args = parser.parse_args(argv)

    filters = SearchFilters(
        tickers=args.tickers, forms=args.forms, sections=args.sections,
        filed_from=args.since, filed_to=args.until,
    )

    settings = get_settings()
    embedder = Embedder(cache_dir=settings.data_dir / "models")
    llm = get_llm()

    print(f"Thinking with {llm.name} (this can take a minute on a laptop CPU)...")
    try:
        with connect(autocommit=True) as conn:
            plan, answer = ask(conn, embedder, llm, args.question, filters)
    except LLMError as exc:
        print(f"\nLLM problem: {exc}")
        return

    print(f"\nUnderstood: {plan.describe()}")

    if answer.facts:
        print("\nFacts (from XBRL data, calculated in Python):")
        for number, fact in enumerate(answer.facts, start=1):
            if number in answer.cited_facts:
                marker = "cited"
            else:
                marker = "not cited"
            print(f"  [F{number}] {fact.text}  ({marker})")

    print("\nAnswer:\n")
    print(textwrap.fill(answer.text, width=100))

    for warning in answer.warnings:
        print(f"\nWarning: {warning}")

    if answer.found:
        print("\nSources:")
    else:
        print("\nPassages searched (none answered the question):")
    for number, source in enumerate(answer.sources, start=1):
        if number in answer.cited:
            marker = "cited"
        else:
            marker = "not cited"
        print(f"  [{number}] {source.citation}  ({marker})")
        print(f"      {source.url}")

    print(f"\n({answer.model}, {answer.seconds:.0f} seconds)")


if __name__ == "__main__":
    main()