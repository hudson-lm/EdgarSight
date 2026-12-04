"""When could the market first react to a filing? That day is "day 0".

Times here are New York wall-clock times. The conversion from UTC happens in
SQL with AT TIME ZONE 'America/New_York', which knows about daylight saving
(New York is UTC-4 in summer and UTC-5 in winter).
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import date, datetime, time

MARKET_OPEN = time(9, 30)
MARKET_CLOSE = time(16, 0)


def session(accepted_ny: datetime, trading_days: set[date]) -> str:
    """Which part of the trading day the filing arrived in (for reporting)."""
    if accepted_ny.date() not in trading_days:
        return "non-trading day"
    clock = accepted_ny.time()
    if clock < MARKET_OPEN:
        return "before open"
    if clock < MARKET_CLOSE:
        return "market hours"
    return "after close"


def event_day(accepted_ny: datetime, trading_days: list[date]) -> date | None:
    """Day 0: the first trading day on which the market could react.

    - accepted on a trading day before 4pm: that same day (before the open, the
      whole day reacts; during trading hours, part of the day does)
    - accepted at or after 4pm, or on a weekend or holiday: the next trading day

    trading_days must be sorted. Returns None when day 0 is after the last day
    we have prices for.
    """
    day = accepted_ny.date()
    position = bisect_left(trading_days, day)
    is_trading_day = position < len(trading_days) and trading_days[position] == day

    if is_trading_day and accepted_ny.time() < MARKET_CLOSE:
        return day

    # The first trading day strictly after the acceptance date.
    after = bisect_right(trading_days, day)
    if after >= len(trading_days):
        return None
    return trading_days[after]