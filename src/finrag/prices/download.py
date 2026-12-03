"""Daily stock prices from Yahoo Finance (yfinance).

yfinance is free but unofficial, so prices are downloaded once and stored in
Postgres. Nothing else in EdgarSight calls Yahoo directly.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import yfinance as yf

# Yahoo column name -> our column name
COLUMNS = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",   # adjusted for splits and dividends: use this for returns
    "Volume": "volume",
}


def normalize(raw: pd.DataFrame) -> pd.DataFrame:
    """yfinance output -> one row per trading day with our column names.

    yfinance returns two header levels, ("Adj Close", "SPY"), even for one
    ticker. We keep only the first level.
    """
    if raw.empty:
        return pd.DataFrame(columns=["trade_date", *COLUMNS.values()])

    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    missing = []
    for name in COLUMNS:
        if name not in df.columns:
            missing.append(name)
    if missing:
        raise ValueError(f"yfinance data is missing columns {missing}. Was auto_adjust=False used?")

    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    df = df.dropna(subset=["adj_close"])          # days without a price are not trading days
    df["trade_date"] = pd.to_datetime(df.index).date
    df["volume"] = df["volume"].fillna(0).astype("int64")
    return df.reset_index(drop=True)[["trade_date", *COLUMNS.values()]]


def fetch_prices(ticker: str, start: date, end: date) -> pd.DataFrame:
    """Daily prices for one ticker. end is exclusive, as in yfinance."""
    raw = yf.download(
        ticker,
        start=start.isoformat(),
        end=end.isoformat(),
        auto_adjust=False,    # keep both Close and Adj Close
        actions=False,
        progress=False,
    )
    return normalize(raw)