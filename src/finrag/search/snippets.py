"""Pick the part of a chunk that best shows why it matched the query."""
from __future__ import annotations

import re

# Very common words that make poor anchors for a preview.
STOP_WORDS = {
    "the", "and", "for", "are", "was", "were", "with", "that", "this", "what",
    "does", "how", "from", "about", "into", "its", "our", "their", "any", "has",
}


def snippet(text: str, query: str, width: int = 320) -> str:
    """A window of about `width` characters around the first good match.

    Tries the whole query as a phrase first, then the longest query word.
    Falls back to the start of the chunk when nothing matches (vector search
    can find a chunk without any shared words).
    """
    flat = text.replace("\n", " ")
    lower = flat.lower()

    anchor = lower.find(query.lower().strip())

    if anchor == -1:
        words = []
        for word in re.findall(r"[a-z0-9]+", query.lower()):
            if len(word) >= 3 and word not in STOP_WORDS:
                words.append(word)
        words.sort(key=len, reverse=True)   # longest words are the most specific
        for word in words:
            anchor = lower.find(word)
            if anchor != -1:
                break

    if anchor == -1:
        start = 0
    else:
        start = max(0, anchor - width // 3)  # show a little context before the match
    end = min(len(flat), start + width)

    piece = flat[start:end].strip()
    if start > 0:
        piece = "…" + piece
    if end < len(flat):
        piece = piece + "…"
    return piece