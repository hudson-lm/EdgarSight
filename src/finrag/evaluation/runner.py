"""Run the question set through each part of EdgarSight and record what happened."""
from __future__ import annotations

from dataclasses import dataclass, field

import psycopg

from finrag.answer.ask import ask, plan_and_filters
from finrag.answer.dedupe import remove_near_duplicates
from finrag.answer.pipeline import MAX_SOURCES, SEARCH_LIMIT
from finrag.embeddings import Embedder
from finrag.evaluation.questions import EvalQuestion
from finrag.evaluation.scoring import (
    hit_at_k, is_relevant, precision_at_k, reciprocal_rank, score_answer, score_plan,
)
from finrag.llm.base import LLMClient, LLMError
from finrag.router.plan import QueryPlan, plan_question, search_text
from finrag.search.balanced import balanced_search
from finrag.search.filters import SearchFilters
from finrag.search.retrieval import SearchResult, search

# Plain search modes, then hybrid with the router's filters (what ask() really uses).
PLAIN_MODES = ["vector", "keyword", "hybrid"]
ROUTED = "hybrid + router"
SETUPS = PLAIN_MODES + [ROUTED]


@dataclass
class RouterRow:
    id: str
    question: str
    checks: dict[str, bool]
    got: str
    expected: str


@dataclass
class RetrievalRow:
    id: str
    setup: str
    flags: list[bool]          # relevant or not, for each source in rank order
    hit: float
    reciprocal_rank: float
    precision: float
    sources: list[str] = field(default_factory=list)


@dataclass
class AnswerRow:
    id: str
    kind: str
    question: str
    text: str
    checks: dict[str, bool | None]
    seconds: float
    warnings: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    error: str = ""


# ---------- router (instant) ----------

def run_router(questions: list[EvalQuestion], companies: dict[str, str]) -> list[RouterRow]:
    rows = []
    for question in questions:
        plan = plan_question(question.question, companies)
        expected = QueryPlan(
            tickers=question.expect.tickers,
            fiscal_years=question.expect.fiscal_years,
            metrics=question.expect.metrics,
        )
        rows.append(RouterRow(
            id=question.id,
            question=question.question,
            checks=score_plan(plan, question.expect),
            got=plan.describe(),
            expected=expected.describe(),
        ))
    return rows


# ---------- retrieval (no LLM, about a minute) ----------

def top_sources(results: list[SearchResult]) -> list[SearchResult]:
    """The same sources the LLM would see: copies removed, first 6 kept."""
    return remove_near_duplicates(results)[:MAX_SOURCES]


def retrieval_row(question: EvalQuestion, setup: str, sources: list[SearchResult]) -> RetrievalRow:
    flags = []
    citations = []
    for source in sources:
        flags.append(is_relevant(source, question.relevant))
        citations.append(source.citation)
    return RetrievalRow(
        id=question.id,
        setup=setup,
        flags=flags,
        hit=hit_at_k(flags),
        reciprocal_rank=reciprocal_rank(flags),
        precision=precision_at_k(flags),
        sources=citations,
    )


def run_retrieval(
    conn: psycopg.Connection,
    embedder: Embedder,
    questions: list[EvalQuestion],
    companies: dict[str, str],
    on_progress=print,
) -> list[RetrievalRow]:
    rows = []
    labelled = []
    for question in questions:
        if question.relevant is not None:
            labelled.append(question)

    for number, question in enumerate(labelled, start=1):
        on_progress(f"  retrieval {number}/{len(labelled)}: {question.id}")

        for mode in PLAIN_MODES:
            results = search(
                conn, embedder, question.question, SearchFilters(), mode=mode, limit=SEARCH_LIMIT
            )
            rows.append(retrieval_row(question, mode, top_sources(results)))

        plan, filters = plan_and_filters(conn, question.question, companies)
        query = search_text(question.question, plan, companies)
        results = balanced_search(conn, embedder, query, filters, limit=SEARCH_LIMIT)
        rows.append(retrieval_row(question, ROUTED, top_sources(results)))
    return rows


# ---------- answers (LLM, slow) ----------

def run_answers(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMClient,
    questions: list[EvalQuestion],
    on_progress=print,
) -> list[AnswerRow]:
    rows = []
    for number, question in enumerate(questions, start=1):
        on_progress(f"  answer {number}/{len(questions)}: {question.id}")
        try:
            _, answer = ask(conn, embedder, llm, question.question)
        except LLMError as exc:
            # Keep going: one timeout shouldn't throw away a 30-minute run.
            rows.append(AnswerRow(
                id=question.id,
                kind=question.kind,
                question=question.question,
                text="",
                checks={},
                seconds=0.0,
                error=str(exc),
            ))
            continue

        citations = []
        for source in answer.sources:
            citations.append(source.citation)
        rows.append(AnswerRow(
            id=question.id,
            kind=question.kind,
            question=question.question,
            text=answer.text,
            checks=score_answer(question.kind, answer),
            seconds=answer.seconds,
            warnings=answer.warnings,
            sources=citations,
        ))
    return rows