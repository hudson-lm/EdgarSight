"""Question in, cited answer out: search -> remove copies -> LLM -> check citations."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import psycopg

from finrag.answer.citations import check_citations
from finrag.answer.dedupe import remove_near_duplicates
from finrag.answer.prompt import NOT_FOUND, SYSTEM_PROMPT, build_user_prompt
from finrag.embeddings import Embedder
from finrag.llm.base import LLMClient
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


def answer_question(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMClient,
    question: str,
    filters: SearchFilters | None = None,
    search_fn=search,
) -> Answer:
    """search_fn can be replaced in tests, so they don't need a database."""
    started = time.monotonic()

    results = search_fn(conn, embedder, question, filters, limit=SEARCH_LIMIT)
    sources = remove_near_duplicates(results)[:MAX_SOURCES]

    if not sources:
        return Answer(
            question=question, text=NOT_FOUND, sources=[], cited=[], invalid_citations=[],
            found=False, model=llm.name, seconds=time.monotonic() - started,
            warnings=["Search found no matching passages. Try fewer filters."],
        )

    text = llm.complete(SYSTEM_PROMPT, build_user_prompt(question, sources))
    check = check_citations(text, len(sources))
    found = NOT_FOUND.lower() not in text.lower()

    if not found:
        text = NOT_FOUND
        check = check_citations(text, len(sources))

    warnings = []
    if check.invalid:
        warnings.append(f"The answer cites sources that don't exist: {check.invalid}.")
    if found and not check.cited:
        warnings.append("The answer has no citations, so it cannot be checked. Treat it with caution.")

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
    )