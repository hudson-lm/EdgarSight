"""Combine several ranked result lists into one with Reciprocal Rank Fusion (RRF)."""
from __future__ import annotations

# The standard constant from the original RRF paper. A larger value makes the
# difference between rank 1 and rank 5 matter less.
RRF_K = 60


def reciprocal_rank_fusion(ranked_lists: list[list[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Merge lists of IDs (best first) into one list of (id, score), best first.

    Each list gives an ID the score 1 / (k + rank), where rank starts at 1.
    Scores from different lists are added up, so an ID that ranks well in
    both vector search and keyword search beats one that is only in one list.

    RRF only looks at positions, never at the raw scores. That matters here:
    a cosine distance and a keyword rank are on completely different scales,
    so they cannot be added directly.
    """
    scores: dict[int, float] = {}
    for ranked in ranked_lists:
        for position, item_id in enumerate(ranked, start=1):
            previous = scores.get(item_id, 0.0)
            scores[item_id] = previous + 1.0 / (k + position)

    merged = list(scores.items())
    merged.sort(key=lambda pair: pair[1], reverse=True)
    return merged