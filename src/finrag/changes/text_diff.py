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

# Running page headers land in different places every year, inside sentences:
# "Table of Contents | Alphabet Inc." in the middle of a risk factor.
PAGE_HEADER = re.compile(
    r"Table of Contents(?:\s*\|\s*[^|\u2022]{0,40}?(?:Inc\.|Corp\.|Corporation|Company))?",
    re.IGNORECASE,
)
BULLET = "\u2022"   # the "•" character: each bullet point is its own sentence
# Two sentences are "the same" if they share at least this share of words, so
# a lightly edited sentence counts as carried over, not as new.
SAME_SENTENCE = 0.7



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
    text = PAGE_HEADER.sub(" ", text)
    text = text.replace(BULLET, ". ")      # a bullet starts a new sentence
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

def word_set(sentence: str) -> set[str]:
    return set(WORD.findall(sentence.lower()))


def jaccard(a: set[str], b: set[str]) -> float:
    """Shared words divided by all distinct words, from 0 to 1."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def unmatched(sentences: list[str], other: list[str]) -> list[str]:
    """Sentences with no exact or near match (SAME_SENTENCE) in `other`.

    Exact matches are checked first because they are cheap; only the rest are
    compared word by word.
    """
    other_keys = set()
    for sentence in other:
        other_keys.add(sentence_key(sentence))

    candidates = []
    for sentence in sentences:
        if sentence_key(sentence) not in other_keys:
            candidates.append(sentence)
    if not candidates:
        return []

    other_sets = []
    for sentence in other:
        other_sets.append(word_set(sentence))

    result = []
    for sentence in candidates:
        words = word_set(sentence)
        matched = False
        for other_words in other_sets:
            if jaccard(words, other_words) >= SAME_SENTENCE:
                matched = True
                break
        if not matched:
            result.append(sentence)
    return result


def sentence_diff(old_text: str, new_text: str) -> SentenceDiff:
    old_sentences = split_sentences(old_text)
    new_sentences = split_sentences(new_text)
    return SentenceDiff(
        n_sentences=len(new_sentences),
        added=unmatched(new_sentences, old_sentences),
        removed=unmatched(old_sentences, new_sentences),
    )