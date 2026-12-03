"""Question in, cited answer out: search -> remove copies -> LLM -> check citations and numbers."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import psycopg

from finrag.answer.citations import check_citations
from finrag.answer.dedupe import remove_near_duplicates
from finrag.answer.numbers import unverified_numbers, fix_dollar_percent
from finrag.answer.prompt import NOT_FOUND, build_system_prompt, build_user_prompt
from finrag.embeddings import Embedder
from finrag.llm.base import LLMClient
from finrag.router.facts import Fact
from finrag.search.filters import SearchFilters
from finrag.search.retrieval import SearchResult, search

SEARCH_LIMIT = 12   # fetch extra, because removing copies shrinks the list
MAX_SOURCES = 6     # how many sources the LLM sees


@dataclass
class Answer:
    question: str
    text: str
    sources: list[SearchResult]
    cited: list[int]
    invalid_citations: list[int]
    found: bool                     # False when the model said the filings don't answer it
    model: str
    seconds: float
    warnings: list[str] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    cited_facts: list[int] = field(default_factory=list)
    invalid_facts: list[int] = field(default_factory=list)
    unverified_numbers: list[str] = field(default_factory=list)


def answer_question(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMClient,
    question: str,
    filters: SearchFilters | None = None,
    search_fn=search,
    facts: list[Fact] | None = None,
    search_query: str | None = None,
) -> Answer:
    """search_fn can be replaced in tests, so they don't need a database.

    facts are exact figures from the router (router/facts.py), shown to the LLM
    before the text sources. An empty list means a pure text question.
    """
    if facts is None:
        facts = []
    started = time.monotonic()

    if search_query is None:
        search_query = question   # search_query: what is searched; question: what the LLM answers
    results = search_fn(conn, embedder, search_query, filters, limit=SEARCH_LIMIT)
    sources = remove_near_duplicates(results)[:MAX_SOURCES]

    if not sources and not facts:
        return Answer(
            question=question, text=NOT_FOUND, sources=[], cited=[], invalid_citations=[],
            found=False, model=llm.name, seconds=time.monotonic() - started,
            warnings=["Search found no matching passages. Try fewer filters."],
        )

    system_prompt = build_system_prompt(has_facts=bool(facts))
    text = llm.complete(system_prompt, build_user_prompt(question, sources, facts))
    text = fix_dollar_percent(text)
    check = check_citations(text, len(sources), len(facts))
    found = NOT_FOUND.lower() not in text.lower()

    # A "not found" answer should not cite anything: the sources don't support it.
    if not found:
        text = NOT_FOUND
        for fact in facts:
            if not fact.available:
                text += " " + fact.text
        check = check_citations(text, len(sources), len(facts))

    evidence = []
    for fact in facts:
        evidence.append(fact.text)
    for source in sources:
        evidence.append(source.text)
    unverified = unverified_numbers(text, evidence)

    warnings = []
    if check.invalid:
        warnings.append(f"The answer cites sources that don't exist: {check.invalid}.")
    if check.invalid_facts:
        warnings.append(f"The answer cites facts that don't exist: {check.invalid_facts}.")
    if found and not check.cited and not check.cited_facts:
        warnings.append("The answer has no citations, so it cannot be checked. Treat it with caution.")
    if unverified:
        warnings.append(
            f"These numbers don't appear in the facts or sources: {unverified}. Check them before relying on them."
        )

    return Answer(
        question=question,
        text=text,
        sources=sources,
        cited=check.cited,
        invalid_citations=check.invalid,
        found=found,
        model=llm.name,
        seconds=time.monotonic() - started,
        warnings=warnings,
        facts=facts,
        cited_facts=check.cited_facts,
        invalid_facts=check.invalid_facts,
        unverified_numbers=unverified,
    )