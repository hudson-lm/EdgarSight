"""Do filings whose text changed a lot behave differently afterwards?

Joins the text changes (6c, section_changes) with the abnormal returns (6b),
splits filings into a low-change and a high-change half, and compares their
CARs. Also reports the rank correlation between change and CAR, which uses
every filing instead of two halves.

    python -m finrag.events.by_change
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
import psycopg

from finrag.config import get_settings
from finrag.db.connection import connect
from finrag.events.study import load_events, load_returns, run_study

RF = "Risk Factors"
MDA = "Management's Discussion and Analysis"

# (label, form or None for both, section). 10-Q Risk Factors are left out on
# purpose: some companies restate the full list in 10-Qs, others list only
# updates or point to the 10-K, so their change scores are not comparable.
SLICES = [
    ("10-K Risk Factors", "10-K", RF),
    ("10-K MD&A", "10-K", MDA),
    ("10-Q MD&A", "10-Q", MDA),
    ("All MD&A", None, MDA),
]
WINDOWS = ["[0,+1]", "[0,+5]", "[0,+20]", "[0,+60]"]
SCORE = "new_share"
RELATIVE = "new_share_vs_company"


@dataclass(frozen=True)
class Comparison:
    n_low: int
    n_high: int
    mean_low: float
    mean_high: float
    difference: float        # high minus low
    t: float                 # Welch t-statistic of the difference
    ci_low: float            # bootstrap 95% interval of the difference
    ci_high: float
    rank_corr: float         # Spearman correlation of score and CAR


# ---------- pure statistics ----------

def split_halves(frame: pd.DataFrame, column: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lower and upper half by `column`. With an odd count, the middle row goes low.

    Ties are broken by accession number so the split is always the same.
    """
    ordered = frame.sort_values([column, "accession_number"]).reset_index(drop=True)
    cut = math.ceil(len(ordered) / 2)
    return ordered.iloc[:cut], ordered.iloc[cut:]


def spearman(x: pd.Series, y: pd.Series) -> float:
    """Rank correlation: do higher scores go with higher CARs, in order, not size?"""
    both = pd.DataFrame({"x": x, "y": y}).dropna()
    if len(both) < 3:
        return math.nan
    ranks_x = both["x"].rank()
    ranks_y = both["y"].rank()
    return float(np.corrcoef(ranks_x, ranks_y)[0, 1])


def welch_t(low: np.ndarray, high: np.ndarray) -> float:
    """t-statistic for a difference in means when the two groups may have different spreads."""
    if len(low) < 2 or len(high) < 2:
        return math.nan
    standard_error = math.sqrt(low.var(ddof=1) / len(low) + high.var(ddof=1) / len(high))
    if standard_error == 0:
        return math.nan
    return float((high.mean() - low.mean()) / standard_error)


def bootstrap_difference(low: np.ndarray, high: np.ndarray, n_boot: int = 5000, seed: int = 42) -> tuple[float, float]:
    """95% interval of (mean high - mean low), resampling each group separately."""
    if len(low) < 2 or len(high) < 2:
        return math.nan, math.nan
    rng = np.random.default_rng(seed)
    low_means = rng.choice(low, size=(n_boot, len(low)), replace=True).mean(axis=1)
    high_means = rng.choice(high, size=(n_boot, len(high)), replace=True).mean(axis=1)
    differences = high_means - low_means
    return float(np.percentile(differences, 2.5)), float(np.percentile(differences, 97.5))

def relative_to_company(frame: pd.DataFrame) -> pd.DataFrame:
    """Add RELATIVE: new_share minus the median new_share of the same ticker."""
    result = frame.copy()
    company_median = result.groupby("ticker")[SCORE].transform("median")
    result[RELATIVE] = result[SCORE] - company_median
    return result


def compare_groups(frame: pd.DataFrame, window: str, score: str = SCORE) -> Comparison:
    rows = frame.dropna(subset=[window, score])
    low, high = split_halves(rows, score)
    low_cars = low[window].to_numpy(dtype=float)
    high_cars = high[window].to_numpy(dtype=float)
    ci_low, ci_high = bootstrap_difference(low_cars, high_cars)
    mean_low = float(low_cars.mean()) if len(low_cars) else math.nan
    mean_high = float(high_cars.mean()) if len(high_cars) else math.nan
    return Comparison(
        n_low=len(low_cars),
        n_high=len(high_cars),
        mean_low=mean_low,
        mean_high=mean_high,
        difference=mean_high - mean_low,
        t=welch_t(low_cars, high_cars),
        ci_low=ci_low,
        ci_high=ci_high,
        rank_corr=spearman(rows[score], rows[window]),
    )


# ---------- data ----------

def load_changes(conn: psycopg.Connection) -> pd.DataFrame:
    rows = conn.execute(
        "SELECT accession_number, title, new_share, change_score FROM section_changes"
    ).fetchall()
    return pd.DataFrame(rows, columns=["accession_number", "title", "new_share", "change_score"])


def join(study: pd.DataFrame, changes: pd.DataFrame) -> pd.DataFrame:
    """One row per filing, section and model: the change score next to the CARs."""
    return study.merge(changes, on="accession_number", how="inner")


def slice_rows(joined: pd.DataFrame, model: str, form: str | None, title: str) -> pd.DataFrame:
    rows = joined[(joined["model"] == model) & (joined["title"] == title)]
    if form is not None:
        rows = rows[rows["form"] == form]
    return rows


# ---------- report ----------

def format_comparison(window: str, c: Comparison) -> str:
    return (
        f"  {window:8} {c.mean_low:+7.2%} ({c.n_low:3})  {c.mean_high:+7.2%} ({c.n_high:3})  "
        f"{c.difference:+7.2%}  {c.t:+6.2f}   [{c.ci_low:+7.2%}, {c.ci_high:+7.2%}]   {c.rank_corr:+5.2f}"
    )


def main() -> None:
    with connect() as conn:
        study = run_study(load_events(conn), load_returns(conn))
        changes = load_changes(conn)
    joined = join(study, changes)

    print("Low / high change = lower / upper half of filings by share of new sentences.")
    print("Difference = high minus low. Rank corr = Spearman correlation of the score and CAR.")
    print("Across companies: raw share of new sentences.")
    print("Within company:   share of new sentences minus that company's median, so each")
    print("                  filing is compared with its own company's usual level.\n")

    for model, label in [("market", "Market-adjusted"), ("beta", "Beta-adjusted")]:
        print(f"=== {label} CARs ===")
        for name, form, title in SLICES:
            rows = relative_to_company(slice_rows(joined, model, form, title))
            median = rows[SCORE].median()
            print(f"\n{name}: {rows['accession_number'].nunique()} filings, median new share {median:.1%}")
            for score, score_label in [(SCORE, "across companies"), (RELATIVE, "within company")]:
                print(f"  {score_label}")
                print("  window   low change      high change     difference     t     95% interval of difference   rank corr")
                for window in WINDOWS:
                    print(format_comparison(window, compare_groups(rows, window, score)))
        print()

    path = get_settings().data_dir / "events" / "returns_by_change.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    joined.to_csv(path, index=False)
    print(f"Joined data saved to {path}")
    print("Caveats: small samples, overlapping windows, and the median is taken over the whole")
    print("period (a real backtest would only use the median of earlier filings).")


if __name__ == "__main__":
    main()