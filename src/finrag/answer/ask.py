"""The full question flow: plan the question, get exact figures, then answer.

Used by the command-line tool now and by the chat page later.
"""
from __future__ import annotations

import psycopg

from finrag.answer.pipeline import Answer, answer_question
from finrag.embeddings import Embedder
from finrag.llm.base import LLMClient
from finrag.router.facts import build_facts
from finrag.router.plan import QueryPlan, filters_from_plan, plan_question
from finrag.search.filters import SearchFilters


def load_companies(conn: psycopg.Connection) -> dict[str, str]:
    companies = {}
    for ticker, name in conn.execute("SELECT ticker, name FROM companies").fetchall():
        companies[ticker] = name
    return companies


def ask(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMClient,
    question: str,
    given_filters: SearchFilters | None = None,
) -> tuple[QueryPlan, Answer]:
    if given_filters is None:
        given_filters = SearchFilters()

    plan = plan_question(question, load_companies(conn))
    filters = filters_from_plan(plan, given_filters)
    facts = build_facts(conn, plan)

    answer = answer_question(conn, embedder, llm, question, filters, facts=facts)
    return plan, answer