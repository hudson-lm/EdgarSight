"""EdgarSight dashboard entry point. Only page flow lives here.

To run:  python -m streamlit run app/dashboard.py
"""
from __future__ import annotations

import streamlit as st

from finrag.dashboard import components as ui
from finrag.dashboard.metrics import add_metrics, derived_concepts, to_wide

st.set_page_config(page_title="EdgarSight", layout="wide")

companies = ui.cached_companies()
if companies.empty:
    st.error("No companies in the database yet. Run the downloader and the loader first.")
    st.stop()

ticker = ui.company_picker(companies)

long_df = ui.cached_annual(ticker)
df = add_metrics(to_wide(long_df))
if df.empty:
    st.warning(f"No annual data for {ticker}.")
    st.stop()

start, end = ui.year_range_picker(df)
view = df.loc[start:end]
latest_fy = int(view.index.max())

name = companies.set_index("ticker").loc[ticker, "name"]
ui.header(name, ticker, latest_fy)
ui.kpi_row(view.loc[latest_fy], latest_fy)
ui.chart_grid(view)
ui.derived_notes(ticker, derived_concepts(long_df))
ui.split_notes(ticker, ui.cached_splits(ticker))
ui.numbers_table(view)