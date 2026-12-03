"""Store daily prices in Postgres."""
from __future__ import annotations

import pandas as pd
import psycopg

BENCHMARK = "SPY"   # the market, for abnormal returns


def save_prices(conn: psycopg.Connection, ticker: str, prices: pd.DataFrame) -> int:
    """Insert or update one ticker's prices. Returns the number of rows written.

    DO UPDATE, not DO NOTHING: Yahoo recomputes adjusted prices for every past
    day whenever a new dividend or split happens, so old rows must be refreshed.
    """
    rows = []
    for row in prices.itertuples(index=False):
        rows.append((
            ticker,
            row.trade_date,
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.adj_close),
            int(row.volume),
        ))

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO stock_prices (ticker, trade_date, open, high, low, close, adj_close, volume)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (ticker, trade_date) DO UPDATE SET
                open = EXCLUDED.open,
                high = EXCLUDED.high,
                low = EXCLUDED.low,
                close = EXCLUDED.close,
                adj_close = EXCLUDED.adj_close,
                volume = EXCLUDED.volume,
                loaded_at = now()
            """,
            rows,
        )
    return len(rows)


def price_summary(conn: psycopg.Connection) -> list[tuple]:
    """(ticker, first day, last day, number of days) for a quick check."""
    return conn.execute(
        """
        SELECT ticker, MIN(trade_date), MAX(trade_date), COUNT(*)
        FROM stock_prices
        GROUP BY ticker
        ORDER BY ticker
        """
    ).fetchall()