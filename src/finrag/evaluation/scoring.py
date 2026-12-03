"""Scoring rules. Pure functions: no database, no LLM, so every rule is unit tested."""
from __future__ import annotations

import re

from finrag.answer.pipeline import Answer
from finrag.evaluation.questions import Expected, Relevant
from finrag.router.plan import QueryPlan
from finrag.search.retrieval import SearchResult

TOP_K = 6   # the LLM sees 6 sources, so that is what we score


# ---------- router ----------

def score_plan(plan: QueryPlan, expect: Expected) -> dict[str, bool]:
    """One True/False per field. Order doesn't matter, so compare sorted lists."""
    return {
        "tickers": sorted(plan.tickers) == sorted(expect.tickers),
        "fiscal_years": sorted(plan.fiscal_years) == sorted(expect.fiscal_years),
        "metrics": sorted(plan.metrics) == sorted(expect.metrics),
    }


# ---------- retrieval ----------

def has_keyword(text: str, keywords: list[str]) -> bool:
    """Case-insensitive, and the keyword must start a word.

    "tariff" matches "tariffs", but "aws" does not match inside "laws".
    """
    for keyword in keywords:
        pattern = re.compile(r"\b" + re.escape(keyword), re.IGNORECASE)
        if pattern.search(text):
            return True
    return False


def is_relevant(result: SearchResult, relevant: Relevant) -> bool:
    if relevant.tickers and result.ticker not in relevant.tickers:
        return False
    if relevant.sections and result.title not in relevant.sections:
        return False
    if relevant.keywords and not has_keyword(result.text, relevant.keywords):
        return False
    return True


def hit_at_k(flags: list[bool], k: int = TOP_K) -> float:
    """1.0 if any of the first k results is relevant, else 0.0."""
    if any(flags[:k]):
        return 1.0
    return 0.0


def reciprocal_rank(flags: list[bool]) -> float:
    """1 / position of the first relevant result: 1st -> 1.0, 2nd -> 0.5, none -> 0.0."""
    for position, flag in enumerate(flags, start=1):
        if flag:
            return 1 / position
    return 0.0


def precision_at_k(flags: list[bool], k: int = TOP_K) -> float:
    """Share of the first k results that are relevant (missing results count as not relevant)."""
    relevant_count = 0
    for flag in flags[:k]:
        if flag:
            relevant_count += 1
    return relevant_count / k


# ---------- answers ----------

def score_answer(kind: str, answer: Answer) -> dict[str, bool | None]:
    """True/False per check. None means the check doesn't apply to this question."""
    if kind == "refusal":
        return {"refused_correctly": not answer.found}

    checks: dict[str, bool | None] = {
        "answered": answer.found,
        "citations_valid": None,
        "numbers_verified": None,
        "facts_cited": None,
    }
    if not answer.found:
        return checks   # nothing to check in a refusal

    no_bad_citations = not answer.invalid_citations and not answer.invalid_facts
    has_citations = bool(answer.cited) or bool(answer.cited_facts)
    checks["citations_valid"] = no_bad_citations and has_citations
    checks["numbers_verified"] = not answer.unverified_numbers

    if kind == "number":
        available = []
        for number, fact in enumerate(answer.facts, start=1):
            if fact.available:
                available.append(number)
        all_cited = True
        for number in available:
            if number not in answer.cited_facts:
                all_cited = False
        checks["facts_cited"] = all_cited
    return checks


# ---------- summaries ----------

def pass_rates(rows: list[dict[str, bool | None]]) -> dict[str, tuple[int, int]]:
    """{check: (passed, applicable)} over many questions, skipping None."""
    totals: dict[str, tuple[int, int]] = {}
    for checks in rows:
        for name, result in checks.items():
            passed, applicable = totals.get(name, (0, 0))
            if result is None:
                totals[name] = (passed, applicable)
                continue
            if result:
                passed += 1
            totals[name] = (passed, applicable + 1)
    return totals


def mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)