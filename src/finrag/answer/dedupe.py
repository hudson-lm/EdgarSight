"""Drop search results that are near-copies of each other.

Companies copy paragraphs (especially risk factors) from filing to filing with
tiny edits. Three copies of one paragraph waste space the LLM could use for
different evidence, so we keep only the newest copy.
"""
from __future__ import annotations

import re

from finrag.search.retrieval import SearchResult

# Share of words two chunks must have in common to count as copies.
SIMILARITY_THRESHOLD = 0.8

WORD = re.compile(r"[a-z]+")   # letters only: numbers and dates often differ between copies


def _words(text: str) -> set[str]:
    return set(WORD.findall(text.lower()))


def similarity(a: str, b: str) -> float:
    """Jaccard similarity: shared words divided by all distinct words (0 to 1)."""
    words_a = _words(a)
    words_b = _words(b)
    if not words_a or not words_b:
        return 0.0
    shared = words_a & words_b
    combined = words_a | words_b
    return len(shared) / len(combined)


def remove_near_duplicates(
    results: list[SearchResult], threshold: float = SIMILARITY_THRESHOLD
) -> list[SearchResult]:
    """Keep the search order, but replace each group of copies by its newest filing."""
    kept: list[SearchResult] = []

    for result in results:
        copy_of = None
        for position, existing in enumerate(kept):
            if similarity(result.text, existing.text) >= threshold:
                copy_of = position
                break

        if copy_of is None:
            kept.append(result)
        elif result.filing_date > kept[copy_of].filing_date:
            kept[copy_of] = result   # same slot, newer copy

    return kept