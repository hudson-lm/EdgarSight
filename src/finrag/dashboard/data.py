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

def load_map_points() -> pd.DataFrame:
    """One row per chunk with its 2D map position (from chunk_map) and labels."""
    df = _query(
        """
        SELECT m.chunk_id, m.x, m.y,
               c.ticker, f.form, f.filing_date, s.title AS section,
               left(ch.text, 160) AS preview
        FROM chunk_map m
        JOIN chunks ch ON ch.id = m.chunk_id
        JOIN filing_sections s ON s.id = ch.section_id
        JOIN filings f ON f.accession_number = s.accession_number
        JOIN companies c ON c.cik = f.cik
        """
    )
    if not df.empty:
        df["x"] = df["x"].astype(float)
        df["y"] = df["y"].astype(float)
    return df