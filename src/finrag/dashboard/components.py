"""Streamlit building blocks. Each function draws one section of the page."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from finrag.dashboard import charts, formatting
from finrag.dashboard.data import list_companies, load_annual, list_splits

DERIVED_NOTES = {
    "gross_profit": "Gross profit is calculated as revenue minus cost of revenue.",
    "total_liabilities": "Total liabilities is calculated as (total liabilities and equity) minus equity.",
}

DEFAULT_YEARS_SHOWN = 10
PERCENT_ROWS = {"gross_margin", "operating_margin", "net_margin", "revenue_growth"}
PER_SHARE_ROWS = {"eps_diluted"}


# ---------- cached data access (Streamlit reruns the script on every click) ----------

@st.cache_data(ttl=600)
def cached_companies() -> pd.DataFrame:
    return list_companies()


@st.cache_data(ttl=600)
def cached_annual(ticker: str) -> pd.DataFrame:
    return load_annual(ticker)

@st.cache_data(ttl=600)
def cached_splits(ticker: str) -> pd.DataFrame:
    return list_splits(ticker)


# ---------- sidebar ----------

def company_picker(companies: pd.DataFrame) -> str:
    names = dict(zip(companies["ticker"], companies["name"]))
    with st.sidebar:
        st.title("EdgarSight")
        return st.selectbox(
            "Company",
            list(names),
            format_func=lambda t: f"{t} · {names[t]}",
        )


def year_range_picker(df: pd.DataFrame) -> tuple[int, int]:
    first, last = int(df.index.min()), int(df.index.max())
    default_start = max(first, last - DEFAULT_YEARS_SHOWN + 1)
    with st.sidebar:
        return st.slider("Fiscal years", first, last, (default_start, last))


# ---------- main sections ----------

def header(name: str, ticker: str, latest_fy: int) -> None:
    st.header(f"{name} ({ticker})")
    st.caption(
        f"Annual figures from SEC 10-K filings (XBRL). Latest fiscal year shown: FY{latest_fy}."
    )


def kpi_row(latest: pd.Series, fy: int) -> None:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        f"Revenue FY{fy}",
        formatting.billions(latest.get("revenue")),
        formatting.yoy_delta(latest.get("revenue_growth")),
    )
    k2.metric(f"Net income FY{fy}", formatting.billions(latest.get("net_income")))
    k3.metric("Gross margin", formatting.percent(latest.get("gross_margin")))
    k4.metric("Free cash flow", formatting.billions(latest.get("free_cash_flow")))


def chart_grid(view: pd.DataFrame) -> None:
    row1 = st.columns(2)
    row1[0].altair_chart(charts.bar_chart(view, "revenue", "Revenue"), width="stretch")
    row1[1].altair_chart(charts.bar_chart(view, "net_income", "Net income"), width="stretch")

    row2 = st.columns(2)
    row2[0].altair_chart(charts.margin_chart(view), width="stretch")
    row2[1].altair_chart(
        charts.bar_chart(view, "free_cash_flow", "Free cash flow (operating cash flow minus capex)"),
        width="stretch",
    )


def derived_notes(ticker: str, derived: list[str]) -> None:
    notes = [DERIVED_NOTES[c] for c in derived if c in DERIVED_NOTES]
    if notes:
        st.info(f"{ticker} does not report some lines directly. " + " ".join(notes))

def split_notes(ticker: str, splits: pd.DataFrame) -> None:
    """List the company's stock splits, since they change per-share values."""
    if splits.empty:
        st.caption(f"{ticker} has had no stock splits in this period.")
        return
    parts = [
        f"{int(row.ratio)}-for-1 on {row.split_date:%d %b %Y}"
        for row in splits.itertuples()
    ]
    st.caption(
        f"Stock splits: {', '.join(parts)}. "
        "Per-share values (EPS) are restated to today's share count."
    )


def numbers_table(view: pd.DataFrame) -> None:
    """Raw values, so every chart can be checked."""
    with st.expander("Show the numbers"):
        table = view.T
        table.columns = [f"FY{y}" for y in table.columns]
        formatted = table.apply(lambda col: [_format_cell(row, v) for row, v in col.items()])
        st.caption(
            "USD millions, except per-share amounts and percentages.\n"
            "Per-share amounts are adjusted for stock splits."
        )
        st.dataframe(formatted, width="stretch")

def _format_cell(row: str, value: float) -> str:
    if pd.isna(value):
        return formatting.MISSING
    if row in PERCENT_ROWS:
        return formatting.percent(value)
    if row in PER_SHARE_ROWS:
        return f"${value:,.2f}"
    return f"${value / 1e6:,.0f}M"