"""How much did a section's text change? Pure functions, no database.

Two measures:
- a change score from word counts (1 - cosine similarity), the usual measure
  in research on filing changes;
- the sentences that were added or removed, so a person can see what changed.

Numbers are ignored in both. Figures change every year ("revenue was $60.9
billion"), and counting them would make every MD&A look heavily rewritten.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

WORD = re.compile(r"[a-z]+")
# A sentence ends at . ! or ? followed by a space and a capital letter or quote.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
NUMBER = re.compile(r"\d[\d,.]*")   # 2024, 60.9, 1,234
MIN_SENTENCE_CHARS = 40   # skip headings and table fragments


@dataclass(frozen=True)
class SentenceDiff:
    n_sentences: int          # sentences in the newer text
    added: list[str]          # in the newer text, not in the older one
    removed: list[str]        # in the older text, not in the newer one


def word_counts(text: str) -> Counter:
    """Lowercase words, numbers left out: "Revenue rose 12%" -> revenue, rose."""
    return Counter(WORD.findall(text.lower()))


def cosine_similarity(a: Counter, b: Counter) -> float | None:
    """1.0 = same word mix, 0.0 = no words in common. None if a text is empty.

    Each text is a vector of word counts; cosine is the angle between them, so
    a section that is simply twice as long with the same wording still scores 1.
    """
    if not a or not b:
        return None
    dot = 0
    for word, count in a.items():
        dot += count * b.get(word, 0)
    norm_a = math.sqrt(sum(count * count for count in a.values()))
    norm_b = math.sqrt(sum(count * count for count in b.values()))
    return dot / (norm_a * norm_b)


def split_sentences(text: str) -> list[str]:
    flat = " ".join(text.split())          # one space everywhere, no line breaks
    sentences = []
    for sentence in SENTENCE_END.split(flat):
        sentence = sentence.strip()
        if len(sentence) >= MIN_SENTENCE_CHARS:
            sentences.append(sentence)
    return sentences


def sentence_key(sentence: str) -> str:
    """How two sentences are compared: case and numbers ignored.

    Every number becomes "#", whatever its length, so "Revenue was $60.9
    billion" and "Revenue was $130.5 billion" count as the same sentence and
    only real wording changes show up as added or removed.
    """
    return NUMBER.sub("#", sentence.lower())


def sentence_diff(old_text: str, new_text: str) -> SentenceDiff:
    old_sentences = split_sentences(old_text)
    new_sentences = split_sentences(new_text)

    old_keys = set()
    for sentence in old_sentences:
        old_keys.add(sentence_key(sentence))
    new_keys = set()
    for sentence in new_sentences:
        new_keys.add(sentence_key(sentence))

    added = []
    for sentence in new_sentences:
        if sentence_key(sentence) not in old_keys:
            added.append(sentence)
    removed = []
    for sentence in old_sentences:
        if sentence_key(sentence) not in new_keys:
            removed.append(sentence)

    return SentenceDiff(n_sentences=len(new_sentences), added=added, removed=removed)