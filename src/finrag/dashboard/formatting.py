"""Turn numbers into display strings. Missing values show as 'n/a'."""
from __future__ import annotations

import pandas as pd

MISSING = "n/a"


def billions(value: float | None) -> str:
    if value is None or pd.isna(value):
        return MISSING
    return f"${value / 1e9:,.1f}B"


def percent(value: float | None) -> str:
    if value is None or pd.isna(value):
        return MISSING
    return f"{value:.1%}"


def yoy_delta(value: float | None) -> str | None:
    """Text for the small arrow under a KPI, or None to hide it."""
    if value is None or pd.isna(value):
        return None
    return f"{value:+.1%} YoY"