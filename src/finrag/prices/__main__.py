"""Download daily prices for the watchlist and the SPY benchmark.

    python -m finrag.prices
    python -m finrag.prices --tickers NVDA SPY

Prices start a year before the watchlist's start_year, because estimating a
stock's beta needs about 250 trading days before the first filing.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from finrag.config import load_watchlist
from finrag.db.connection import connect
from finrag.prices.download import fetch_prices
from finrag.prices.loader import BENCHMARK, price_summary, save_prices


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download daily prices into stock_prices")
    parser.add_argument("--tickers", nargs="+", default=[])
    args = parser.parse_args(argv)

    watchlist = load_watchlist()
    tickers = args.tickers
    if not tickers:
        tickers = watchlist.tickers + [BENCHMARK]

    start = date(watchlist.start_year - 1, 1, 1)
    end = date.today() + timedelta(days=1)   # yfinance's end date is exclusive

    with connect() as conn:
        for ticker in tickers:
            prices = fetch_prices(ticker, start, end)
            if prices.empty:
                print(f"{ticker}: no data (check the ticker or your internet connection)")
                continue
            count = save_prices(conn, ticker, prices)
            print(f"{ticker}: {count} days")

        print("\nIn the database:")
        for ticker, first, last, days in price_summary(conn):
            print(f"  {ticker:5} {first} to {last}  ({days} days)")


if __name__ == "__main__":
    main()