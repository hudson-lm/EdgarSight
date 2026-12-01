"""The full question flow: plan the question, get exact figures, then answer.

Used by the command-line tool now and by the chat page later.
"""
from __future__ import annotations

import psycopg

from finrag.answer.pipeline import Answer, answer_question
from finrag.embeddings import Embedder
from finrag.llm.base import LLMClient
from finrag.router.facts import build_facts
from finrag.router.filings import fiscal_year_filings
from finrag.router.plan import QueryPlan, filters_from_plan, plan_question
from finrag.search.balanced import balanced_search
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

    companies = load_companies(conn)
    plan = plan_question(question, companies)

    year_filings = []
    if plan.fiscal_years:
        # No company named: look at every company's filings for that year.
        tickers = given_filters.tickers or plan.tickers or list(companies)
        year_filings = fiscal_year_filings(conn, tickers, plan.fiscal_years)

    filters = filters_from_plan(plan, given_filters, year_filings)
    facts = build_facts(conn, plan)

    answer = answer_question(
        conn, embedder, llm, question, filters, search_fn=balanced_search, facts=facts
    )
    return plan, answer