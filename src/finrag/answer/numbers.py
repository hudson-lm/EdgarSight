"""Flag numbers in an answer that don't appear in the facts or sources.

A small model may round, recalculate or simply invent a figure. Every number
in the answer must be traceable to the evidence we gave it; anything else is
reported, so the reader knows to double-check it.
"""
from __future__ import annotations

import re

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
CITATION = re.compile(r"\[F?\d+\]")
DOLLAR_PERCENT = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)%")


def _to_float(token: str) -> float:
    return float(token.replace(",", ""))


def _decimals(token: str) -> int:
    if "." not in token:
        return 0
    return len(token.split(".")[1])


def _is_ignorable(token: str) -> bool:
    """Years (2025) and small counts ("3 years", "Item 7") aren't financial figures."""
    if "." in token:
        return False
    value = _to_float(token)
    return value <= 31 or 1900 <= value <= 2100


def evidence_numbers(texts: list[str]) -> list[float]:
    numbers = []
    for text in texts:
        for token in NUMBER.findall(text):
            value = _to_float(token)
            numbers.append(value)
            # Filing tables are in millions ("195,201"); answers often say billions ("195.2").
            numbers.append(value / 1000)
    return numbers


def unverified_numbers(answer: str, evidence_texts: list[str]) -> list[str]:
    """Numbers in the answer that match no number in the evidence, even after rounding."""
    allowed = evidence_numbers(evidence_texts)
    text = CITATION.sub(" ", answer)   # [F1] is a citation, not a figure

    unverified = []
    for token in NUMBER.findall(text):
        token = token.rstrip(",")
        if not token or _is_ignorable(token):
            continue

        value = _to_float(token)
        places = _decimals(token)
        matched = False
        for candidate in allowed:
            # "114%" matches 114.2 from the facts; "130.5" matches 130.50.
            if round(candidate, places) == value:
                matched = True
                break
        if not matched and token not in unverified:
            unverified.append(token)
    return unverified

def fix_dollar_percent(text: str) -> str:
    """Small models sometimes write "$114.2%". A figure can't be both, so keep the %."""
    return DOLLAR_PERCENT.sub(r"\1%", text)