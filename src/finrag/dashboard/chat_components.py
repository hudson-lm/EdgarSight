"""Streamlit building blocks for the Ask page."""
from __future__ import annotations

from dataclasses import dataclass

import psycopg
import streamlit as st

from finrag.answer.ask import ask
from finrag.dashboard.chat_format import (
    ChatTurn, answer_markdown, escape_dollars, fact_rows, footer_text, source_rows,
)
from finrag.dashboard.components import cached_companies
from finrag.dashboard.map_components import cached_embedder
from finrag.db.connection import connect
from finrag.llm.base import LLMClient, LLMError
from finrag.llm.factory import get_llm
from finrag.search.filters import SearchFilters

HISTORY_KEY = "chat_history"
PENDING_KEY = "pending_question"

EXAMPLE_QUESTIONS = [
    "What was NVIDIA's revenue growth in FY2025, and what drove it?",
    "Compare Apple and Microsoft gross margin in 2025",
    "What does Apple say about the impact of tariffs?",
    "How does NVIDIA describe US export restrictions on sales to China?",
]


@dataclass(frozen=True)
class ChatControls:
    tickers: list[str]
    forms: list[str]


# ---------- cached resources ----------

@st.cache_resource
def cached_llm() -> LLMClient:
    # One client for the whole app, like the embedder.
    return get_llm()


# ---------- session state ----------

def history() -> list[ChatTurn]:
    if HISTORY_KEY not in st.session_state:
        st.session_state[HISTORY_KEY] = []
    return st.session_state[HISTORY_KEY]


def take_pending_question() -> str | None:
    """A question chosen from the example buttons, used once."""
    return st.session_state.pop(PENDING_KEY, None)


# ---------- sidebar ----------

def sidebar() -> ChatControls:
    with st.sidebar:
        st.subheader("Filters (optional)")
        st.caption("Leave empty to let EdgarSight work out the company and year from your question.")

        companies = cached_companies()
        all_tickers = companies["ticker"].tolist()
        tickers = st.multiselect("Only these companies", all_tickers, default=[])
        forms = st.multiselect("Only these forms", ["10-K", "10-Q"], default=[])

        st.subheader("Try an example")
        for number, example in enumerate(EXAMPLE_QUESTIONS):
            if st.button(example, key=f"example_{number}", width="stretch"):
                st.session_state[PENDING_KEY] = example

        st.divider()
        if st.button("Clear chat", width="stretch"):
            st.session_state[HISTORY_KEY] = []
            st.rerun()

    return ChatControls(tickers=tickers, forms=forms)


# ---------- asking ----------

def run_question(question: str, controls: ChatControls) -> ChatTurn:
    turn = ChatTurn(question=question)
    filters = SearchFilters(tickers=controls.tickers, forms=controls.forms)
    try:
        with connect(autocommit=True) as conn:
            plan, answer = ask(conn, cached_embedder(), cached_llm(), question, filters)
    except LLMError as exc:
        turn.error = f"The language model failed: {exc}"
        return turn
    except psycopg.OperationalError as exc:
        turn.error = f"Could not reach the database. Is Docker running? ({exc})"
        return turn

    turn.understood = plan.describe()
    turn.answer = answer
    return turn


# ---------- showing a turn ----------

def show_facts(turn: ChatTurn) -> None:
    rows = fact_rows(turn.answer)
    if not rows:
        return
    with st.expander(f"Facts from XBRL data ({len(rows)})"):
        st.caption("Exact figures calculated in Python. The model is told to copy them, never to calculate.")
        for row in rows:
            if not row.available:
                marker = "no data"
            elif row.cited:
                marker = "cited"
            else:
                marker = "not cited"
            st.markdown(f"**[{row.label}]** {escape_dollars(row.text)}  \n*{marker}*")


def show_sources(turn: ChatTurn) -> None:
    rows = source_rows(turn.answer, turn.question)
    if not rows:
        return
    if turn.answer.found:
        title = f"Sources ({len(rows)})"
    else:
        title = f"Passages searched, none answered the question ({len(rows)})"
    with st.expander(title):
        for row in rows:
            if row.cited:
                marker = "cited"
            else:
                marker = "not cited"
            st.markdown(f"**[{row.number}]** [{row.citation}]({row.url})  \n*{marker}*")
            st.caption(escape_dollars(row.preview))


def show_turn(turn: ChatTurn) -> None:
    with st.chat_message("user"):
        st.markdown(escape_dollars(turn.question))

    with st.chat_message("assistant"):
        if turn.error:
            st.error(turn.error)
            return

        answer = turn.answer
        st.caption(f"Understood: {turn.understood}")
        st.markdown(answer_markdown(answer))
        for warning in answer.warnings:
            st.warning(warning)
        show_facts(turn)
        show_sources(turn)
        st.caption(footer_text(answer))