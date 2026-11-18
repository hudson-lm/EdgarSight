from __future__ import annotations

import pandas as pd

from finrag.db.connection import connect


def _query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        columns = [col.name for col in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columns)


def list_companies() -> pd.DataFrame:
    return _query("SELECT ticker, name FROM companies ORDER BY ticker")


def load_annual(ticker: str) -> pd.DataFrame:
    """Long format: one row per (fiscal year, concept).

    The fiscal year is taken from the year the period ends in. That matches how
    these companies name their years (e.g. Apple's FY2025 ends in September 2025).
    """
    df = _query(
        """
        SELECT EXTRACT(YEAR FROM period_end)::int AS fy,
               period_end,
               concept,
               adjusted_value AS value,  -- per-share values restated for stock splits
               is_derived
        FROM annual_financials_adjusted
        WHERE ticker = %s
        ORDER BY period_end
        """,
        (ticker,),
    )
    # Postgres NUMERIC arrives as Python Decimal
    df["value"] = df["value"].astype(float)
    return df

def list_splits(ticker: str) -> pd.DataFrame:
    return _query(
        """
        SELECT s.split_date, s.ratio
        FROM stock_splits s
        JOIN companies c ON c.cik = s.cik
        WHERE c.ticker = %s
        ORDER BY s.split_date
        """,
        (ticker,),
    )