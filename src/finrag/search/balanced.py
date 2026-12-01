"""Search each company separately, so a comparison question gets sources from all of them.

One search over AAPL and MSFT together returns the best chunks overall, and
those can all be Apple's. Searching per company and taking turns
(Apple 1, Microsoft 1, Apple 2, Microsoft 2, ...) keeps the sources balanced.
"""
from __future__ import annotations

from dataclasses import replace

import psycopg

from finrag.embeddings import Embedder
from finrag.search.filters import SearchFilters
from finrag.search.retrieval import SearchResult, search


def take_turns(lists: list[list[SearchResult]]) -> list[SearchResult]:
    """[[A1, A2], [M1, M2, M3]] -> [A1, M1, A2, M2, M3]"""
    mixed = []
    longest = 0
    for results in lists:
        longest = max(longest, len(results))
    for position in range(longest):
        for results in lists:
            if position < len(results):
                mixed.append(results[position])
    return mixed


def balanced_search(
    conn: psycopg.Connection,
    embedder: Embedder,
    query: str,
    filters: SearchFilters | None = None,
    limit: int = 8,
    search_fn=search,
) -> list[SearchResult]:
    """Same inputs and output as search(). Only differs when several tickers are given."""
    if filters is None or len(filters.tickers) <= 1:
        return search_fn(conn, embedder, query, filters, limit=limit)

    per_company = []
    for ticker in filters.tickers:
        one_company = replace(filters, tickers=[ticker])
        per_company.append(search_fn(conn, embedder, query, one_company, limit=limit))

    return take_turns(per_company)[:limit]