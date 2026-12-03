"""The event study: every 10-K and 10-Q, its day 0, and its CARs."""
from __future__ import annotations

import pandas as pd
import psycopg

from finrag.events.returns import WINDOWS, event_cars, summarize
from finrag.events.timing import event_day, session
from finrag.prices.loader import BENCHMARK


def load_returns(conn: psycopg.Connection) -> pd.DataFrame:
    """Daily returns: one row per trading day, one column per ticker."""
    rows = conn.execute(
        "SELECT trade_date, ticker, ret FROM daily_returns ORDER BY trade_date"
    ).fetchall()
    long = pd.DataFrame(rows, columns=["trade_date", "ticker", "ret"])
    wide = long.pivot(index="trade_date", columns="ticker", values="ret")
    return wide.sort_index()


def load_events(conn: psycopg.Connection) -> pd.DataFrame:
    """Filings with their acceptance time converted to New York wall-clock time.

    AT TIME ZONE 'America/New_York' applies daylight saving correctly: 20:07
    UTC is 16:07 in October (after the close) but 15:07 in January (during trading).
    """
    rows = conn.execute(
        """
        SELECT f.accession_number, c.ticker, f.form, f.filing_date,
               f.accepted_at AT TIME ZONE 'America/New_York' AS accepted_ny
        FROM filings f
        JOIN companies c ON c.cik = f.cik
        WHERE f.form IN ('10-K', '10-Q')
        ORDER BY f.accepted_at
        """
    ).fetchall()
    return pd.DataFrame(rows, columns=["accession_number", "ticker", "form", "filing_date", "accepted_ny"])


def run_study(events: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    """One row per filing and model, with a column per window."""
    trading_days = list(returns.index)
    trading_set = set(trading_days)

    rows = []
    for event in events.itertuples(index=False):
        day0 = event_day(event.accepted_ny, trading_days)
        when = session(event.accepted_ny, trading_set)
        if day0 is None or event.ticker not in returns.columns:
            cars = {"market": {}, "beta": {}}
        else:
            cars = event_cars(returns, event.ticker, BENCHMARK, day0)

        for model in ["market", "beta"]:
            row = {
                "accession_number": event.accession_number,
                "ticker": event.ticker,
                "form": event.form,
                "accepted_ny": event.accepted_ny,
                "session": when,
                "day0": day0,
                "model": model,
            }
            for name in WINDOWS:
                row[name] = cars[model].get(name)
            rows.append(row)
    return pd.DataFrame(rows)


def summary_table(study: pd.DataFrame, model: str, form: str | None = None) -> pd.DataFrame:
    """Mean CAR, t-statistic and bootstrap interval for each window."""
    subset = study[study["model"] == model]
    if form is not None:
        subset = subset[subset["form"] == form]

    rows = []
    for name in WINDOWS:
        cars = subset[name].dropna().tolist()
        stats = summarize(cars)
        stats["window"] = name
        rows.append(stats)
    return pd.DataFrame(rows).set_index("window")