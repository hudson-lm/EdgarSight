"""Search the filings from the command line.

Examples:
    python -m finrag.search "supply chain risks in China"
    python -m finrag.search "AI chip export restrictions" --tickers NVDA --form 10-K
    python -m finrag.search "share repurchases" --section "Management's Discussion and Analysis" --since 2025-01-01
    python -m finrag.search "Vision Pro" --mode keyword
"""
from __future__ import annotations

import argparse
import textwrap
from datetime import date

from finrag.config import get_settings
from finrag.db.connection import connect
from finrag.embeddings import Embedder
from finrag.search.filters import SearchFilters
from finrag.search.retrieval import search
from finrag.search.snippets import snippet

PREVIEW_CHARS = 400


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Search SEC filings")
    parser.add_argument("query", help="What to search for, in plain English")
    parser.add_argument("--tickers", nargs="+", default=[], help="Only these companies")
    parser.add_argument("--form", nargs="+", default=[], dest="forms", help="10-K and/or 10-Q")
    parser.add_argument("--section", nargs="+", default=[], dest="sections",
                        help='Section titles, e.g. "Risk Factors"')
    parser.add_argument("--since", type=date.fromisoformat, help="Filed on or after (YYYY-MM-DD)")
    parser.add_argument("--until", type=date.fromisoformat, help="Filed on or before (YYYY-MM-DD)")
    parser.add_argument("--mode", choices=["hybrid", "vector", "keyword"], default="hybrid")
    parser.add_argument("--limit", type=int, default=5, help="Number of results")
    args = parser.parse_args(argv)

    filters = SearchFilters(
        tickers=args.tickers,
        forms=args.forms,
        sections=args.sections,
        filed_from=args.since,
        filed_to=args.until,
    )

    settings = get_settings()
    embedder = Embedder(cache_dir=settings.data_dir / "models")

    with connect(autocommit=True) as conn:
        results = search(conn, embedder, args.query, filters, mode=args.mode, limit=args.limit)

    if not results:
        print("No results.")
        return

    for number, result in enumerate(results, start=1):
        found_by = []
        if result.vector_rank is not None:
            found_by.append(f"vector #{result.vector_rank}")
        if result.keyword_rank is not None:
            found_by.append(f"keyword #{result.keyword_rank}")

        print(f"\n[{number}] {result.citation}")
        print(f"    score {result.score:.4f}  (found by: {', '.join(found_by)})")
        preview = snippet(result.text, args.query, width=PREVIEW_CHARS)
        print(textwrap.indent(textwrap.fill(preview, width=100), "    "))


if __name__ == "__main__":
    main()