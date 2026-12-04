"""Abnormal returns and cumulative abnormal returns (CAR) around an event.

All functions work on a table of daily returns: one row per trading day, one
column per ticker, including the benchmark (SPY).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# Name -> (first day, last day), counted in trading days from day 0.
WINDOWS = {
    "pre[-5,-1]": (-5, -1),
    "[0,+1]": (0, 1),
    "[0,+5]": (0, 5),
    "[0,+20]": (0, 20),
    "[0,+60]": (0, 60),
}

# Market model: estimate alpha and beta on days -250 to -30, well before the
# event, so nothing from the event period leaks into the estimate.
ESTIMATION = (-250, -30)
MIN_ESTIMATION_DAYS = 120


def market_adjusted(returns: pd.DataFrame, ticker: str, benchmark: str) -> pd.Series:
    """Abnormal return = stock return - market return (assumes beta = 1)."""
    return returns[ticker] - returns[benchmark]


def estimate_alpha_beta(stock: pd.Series, market: pd.Series) -> tuple[float, float] | None:
    """Least-squares fit of stock = alpha + beta * market. None if too few days."""
    both = pd.DataFrame({"stock": stock, "market": market}).dropna()
    if len(both) < MIN_ESTIMATION_DAYS:
        return None
    market_variance = both["market"].var()
    if market_variance == 0:
        return None
    beta = both["stock"].cov(both["market"]) / market_variance
    alpha = both["stock"].mean() - beta * both["market"].mean()
    return alpha, beta


def day_position(returns: pd.DataFrame, day0) -> int | None:
    """Row number of day 0 in the returns table."""
    try:
        return returns.index.get_loc(day0)
    except KeyError:
        return None


def window_sum(abnormal: pd.Series, position: int, first: int, last: int) -> float | None:
    """Sum of abnormal returns from day `first` to day `last` (both included).

    None if the window runs past the data we have (e.g. day +60 of a filing
    from last month) or has a missing day, so a partial window never counts.
    """
    start = position + first
    end = position + last
    if start < 0 or end >= len(abnormal):
        return None
    values = abnormal.iloc[start:end + 1]
    if values.isna().any():
        return None
    return float(values.sum())


def event_cars(
    returns: pd.DataFrame, ticker: str, benchmark: str, day0
) -> dict[str, dict[str, float | None]]:
    """{"market": {window: CAR}, "beta": {window: CAR}} for one event."""
    position = day_position(returns, day0)
    empty = {}
    for name in WINDOWS:
        empty[name] = None
    if position is None:
        return {"market": dict(empty), "beta": dict(empty)}

    simple = market_adjusted(returns, ticker, benchmark)
    result = {"market": {}, "beta": {}}
    for name, (first, last) in WINDOWS.items():
        result["market"][name] = window_sum(simple, position, first, last)

    # Beta-adjusted: expected return = alpha + beta * market.
    est_start = max(0, position + ESTIMATION[0])
    est_end = position + ESTIMATION[1]
    fit = None
    if est_end > est_start:
        stock_past = returns[ticker].iloc[est_start:est_end + 1]
        market_past = returns[benchmark].iloc[est_start:est_end + 1]
        fit = estimate_alpha_beta(stock_past, market_past)

    if fit is None:
        result["beta"] = dict(empty)
    else:
        alpha, beta = fit
        adjusted = returns[ticker] - (alpha + beta * returns[benchmark])
        for name, (first, last) in WINDOWS.items():
            result["beta"][name] = window_sum(adjusted, position, first, last)
    return result


# ---------- statistics ----------

def summarize(cars: list[float], n_boot: int = 5000, seed: int = 42) -> dict[str, float]:
    """Mean CAR, its t-statistic and a bootstrap 95% confidence interval."""
    values = np.array(cars, dtype=float)
    n = len(values)
    if n < 2:
        return {"n": n, "mean": math.nan, "median": math.nan, "t": math.nan,
                "ci_low": math.nan, "ci_high": math.nan, "positive": math.nan}

    mean = values.mean()
    standard_error = values.std(ddof=1) / math.sqrt(n)
    t_stat = mean / standard_error if standard_error > 0 else math.nan

    # Bootstrap: resample the CARs with replacement many times and look at the
    # spread of the means. A fixed seed makes the result repeatable.
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(n_boot, n), replace=True)
    means = samples.mean(axis=1)

    return {
        "n": n,
        "mean": float(mean),
        "median": float(np.median(values)),
        "t": float(t_stat),
        "ci_low": float(np.percentile(means, 2.5)),
        "ci_high": float(np.percentile(means, 97.5)),
        "positive": float((values > 0).mean()),
    }