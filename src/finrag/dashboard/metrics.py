from __future__ import annotations

import numpy as np
import pandas as pd


def to_wide(long_df: pd.DataFrame) -> pd.DataFrame:
    """One row per fiscal year, one column per concept."""
    if long_df.empty:
        return pd.DataFrame()
    wide = long_df.pivot_table(index="fy", columns="concept", values="value", aggfunc="last")
    wide.columns.name = None
    return wide.sort_index()


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    """A column, or all-NaN if the company never reports that concept."""
    if name in df.columns:
        return df[name]
    return pd.Series(np.nan, index=df.index)


def add_metrics(wide: pd.DataFrame) -> pd.DataFrame:
    out = wide.copy()
    revenue = _col(out, "revenue")

    out["gross_margin"] = _col(out, "gross_profit") / revenue
    out["operating_margin"] = _col(out, "operating_income") / revenue
    out["net_margin"] = _col(out, "net_income") / revenue
    out["free_cash_flow"] = _col(out, "operating_cash_flow") - _col(out, "capex")
    out["revenue_growth"] = revenue.pct_change(fill_method=None)
    return out


def derived_concepts(long_df: pd.DataFrame) -> list[str]:
    """Concepts that were calculated by us (not reported) in at least one year."""
    if long_df.empty:
        return []
    return sorted(long_df.loc[long_df["is_derived"], "concept"].unique())