"""Exact figures for a question, read from the XBRL data and calculated in Python.

The LLM never produces these numbers: it only receives them, already formatted,
and is told to copy them. That is the "no LLM-generated figures" rule.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg

from finrag.router.plan import QueryPlan

# Metrics we calculate from other concepts: metric -> (numerator, denominator or subtrahend).
RATIOS = {
    "gross_margin": ("gross_profit", "revenue"),
    "operating_margin": ("operating_income", "revenue"),
    "net_margin": ("net_income", "revenue"),
}
DIFFERENCES = {
    "free_cash_flow": ("operating_cash_flow", "capex"),
}

LABELS = {
    "revenue": "revenue",
    "net_income": "net income",
    "gross_profit": "gross profit",
    "operating_income": "operating income",
    "eps_diluted": "diluted EPS (split-adjusted)",
    "rnd_expense": "R&D expense",
    "operating_cash_flow": "operating cash flow",
    "free_cash_flow": "free cash flow (operating cash flow minus capex)",
    "capex": "capital expenditure",
    "total_assets": "total assets",
    "total_liabilities": "total liabilities",
    "stockholders_equity": "stockholders' equity",
    "gross_margin": "gross margin",
    "operating_margin": "operating margin",
    "net_margin": "net margin",
}
PERCENT_METRICS = {"gross_margin", "operating_margin", "net_margin"}
PER_SHARE_METRICS = {"eps_diluted"}


@dataclass(frozen=True)
class YearValue:
    value: float
    period_end: date
    filed_date: date


@dataclass(frozen=True)
class Fact:
    ticker: str
    metric: str
    fiscal_year: int
    text: str   # the formatted line the LLM sees, e.g. "NVDA revenue, FY2025 ...: $130.50 billion. ..."
    available: bool = True   # CHANGED: False for "no data" facts


# ---------- reading the data ----------

def concepts_needed(metrics: list[str]) -> list[str]:
    needed = []
    for metric in metrics:
        if metric in RATIOS:
            parts = RATIOS[metric]
        elif metric in DIFFERENCES:
            parts = DIFFERENCES[metric]
        else:
            parts = (metric,)
        for concept in parts:
            if concept not in needed:
                needed.append(concept)
    return needed


def load_values(
    conn: psycopg.Connection, tickers: list[str], concepts: list[str]
) -> dict[tuple[str, str], dict[int, YearValue]]:
    """{(ticker, concept): {fiscal_year: YearValue}} from the split-adjusted annual view."""
    rows = conn.execute(
        """
        SELECT ticker, concept, EXTRACT(YEAR FROM period_end)::int AS fiscal_year,
               period_end, adjusted_value, filed_date
        FROM annual_financials_adjusted
        WHERE ticker = ANY(%s) AND concept = ANY(%s)
        ORDER BY period_end
        """,
        (tickers, concepts),
    ).fetchall()

    values: dict[tuple[str, str], dict[int, YearValue]] = {}
    for ticker, concept, fiscal_year, period_end, value, filed_date in rows:
        series = values.setdefault((ticker, concept), {})
        # ORDER BY period_end: if a year somehow appears twice, the later one wins.
        series[fiscal_year] = YearValue(float(value), period_end, filed_date)
    return values


# ---------- calculating ----------

def metric_series(
    values: dict[tuple[str, str], dict[int, YearValue]], ticker: str, metric: str
) -> dict[int, YearValue]:
    """One value per fiscal year for a metric, calculating ratios and differences."""
    if metric not in RATIOS and metric not in DIFFERENCES:
        return values.get((ticker, metric), {})

    if metric in RATIOS:
        first_concept, second_concept = RATIOS[metric]
    else:
        first_concept, second_concept = DIFFERENCES[metric]
    first = values.get((ticker, first_concept), {})
    second = values.get((ticker, second_concept), {})

    series = {}
    for year, a in first.items():
        b = second.get(year)
        if b is None:
            continue
        if metric in RATIOS:
            if b.value == 0:
                continue
            result = a.value / b.value
        else:
            result = a.value - b.value
        filed = max(a.filed_date, b.filed_date)
        series[year] = YearValue(result, a.period_end, filed)
    return series


def format_value(metric: str, value: float) -> str:
    if metric in PERCENT_METRICS:
        return f"{value * 100:.1f}%"
    if metric in PER_SHARE_METRICS:
        return f"${value:,.2f}"
    if abs(value) >= 1e9:
        return f"${value / 1e9:,.2f} billion"
    return f"${value / 1e6:,.0f} million"


def format_change(metric: str, current: float, previous: float) -> str:
    """The change in both forms people ask for: "+$69.58 billion (+114.2%)".

    Giving the amount as well as the percentage means the LLM never has to
    subtract two numbers itself (small models get that wrong).
    """
    if metric in PERCENT_METRICS:
        points = (current - previous) * 100
        return f"{points:+.1f} percentage points"

    difference = current - previous
    if difference >= 0:
        sign = "+"
    else:
        sign = "-"
    amount = sign + format_value(metric, abs(difference))

    if previous <= 0:
        return f"{amount} (percentage not meaningful, previous year was zero or negative)"
    percent = (current / previous - 1) * 100
    return f"{amount} ({percent:+.1f}%)"


def describe_fact(ticker: str, metric: str, year: int, series: dict[int, YearValue]) -> str:
    current = series[year]
    label = LABELS.get(metric, metric)
    text = (
        f"{ticker} {label}, FY{year} (year ended {current.period_end:%d %b %Y}): "
        f"{format_value(metric, current.value)}."
    )
    previous = series.get(year - 1)
    if previous is not None:
        text += (
            f" FY{year - 1}: {format_value(metric, previous.value)}."
            f" Change: {format_change(metric, current.value, previous.value)}."
        )
    # CHANGED: the value is the latest reported one, which can come from a later
    # 10-K (last year's column), so don't claim it is from this year's 10-K.
    text += (
        " Source: XBRL data, latest figure as reported in the 10-K"
        f" filed {current.filed_date:%d %b %Y}."
    )
    return text


def facts_from_values(
    values: dict[tuple[str, str], dict[int, YearValue]], plan: QueryPlan
) -> list[Fact]:
    facts = []
    for ticker in plan.tickers:
        for metric in plan.metrics:
            series = metric_series(values, ticker, metric)
            label = LABELS.get(metric, metric)

            if not series:
                # CHANGED: mark it as "no data"
                text = f"{ticker} {label}: no data available."
                facts.append(Fact(ticker, metric, 0, text, available=False))
                continue

            years = plan.fiscal_years
            if not years:
                years = [max(series)]   # no year asked: use the latest

            for year in years:
                if year + 1 in years and year + 1 in series and year in series:
                    continue
                if year not in series:
                    latest = max(series)
                    text = f"{ticker} {label}: no data for FY{year} (latest available is FY{latest})."
                    # CHANGED: mark it as "no data"
                    facts.append(Fact(ticker, metric, year, text, available=False))
                    continue
                facts.append(Fact(ticker, metric, year, describe_fact(ticker, metric, year, series)))
    return facts


def build_facts(conn: psycopg.Connection, plan: QueryPlan) -> list[Fact]:
    if not plan.is_number_question:
        return []
    values = load_values(conn, plan.tickers, concepts_needed(plan.metrics))
    return facts_from_values(values, plan)