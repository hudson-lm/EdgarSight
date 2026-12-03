"""Ask page: questions in, cited answers out. Only page flow lives here."""
from __future__ import annotations

import streamlit as st

from finrag.dashboard import chat_components as ui

st.set_page_config(page_title="EdgarSight · Ask", layout="wide")

st.header("Ask the filings")
st.caption(
    "Answers come only from SEC filings, with citations. Figures come from XBRL data. "
    "This is a research tool, not financial advice."
)

controls = ui.sidebar()

# Earlier questions and answers, oldest first.
for turn in ui.history():
    ui.show_turn(turn)

typed = st.chat_input("Ask about AAPL, MSFT, NVDA, GOOGL, META, AMZN or TSLA")
question = typed or ui.take_pending_question()

if question:
    with st.spinner("Searching the filings and writing an answer (this can take a minute)..."):
        turn = ui.run_question(question, controls)
    ui.history().append(turn)
    ui.show_turn(turn)