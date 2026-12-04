from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from finrag.events.returns import (
    estimate_alpha_beta, event_cars, market_adjusted, summarize, window_sum,
)
from finrag.events.study import run_study, summary_table


def synthetic_returns(n_days=400, beta=1.2, alpha=0.0002, bump_day=300, bump=0.05):
    """A stock that follows the market exactly, plus a +5% jump on one day."""
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2023-01-02", periods=n_days).date
    market = rng.normal(0.0005, 0.01, n_days)
    stock = alpha + beta * market
    stock[bump_day] += bump
    return pd.DataFrame({"SPY": market, "XYZ": stock}, index=days)


def test_window_sum_and_incomplete_windows():
    abnormal = pd.Series([0.01, 0.02, -0.01, 0.03])
    assert window_sum(abnormal, position=1, first=0, last=1) == pytest.approx(0.01)
    assert window_sum(abnormal, position=1, first=-1, last=-1) == pytest.approx(0.01)
    assert window_sum(abnormal, position=3, first=0, last=1) is None     # runs past the data
    assert window_sum(abnormal, position=0, first=-1, last=0) is None    # starts before the data


def test_market_adjusted_is_stock_minus_market():
    returns = pd.DataFrame({"SPY": [0.01, -0.02], "XYZ": [0.03, -0.01]})
    assert market_adjusted(returns, "XYZ", "SPY").tolist() == pytest.approx([0.02, 0.01])


def test_alpha_and_beta_are_recovered():
    returns = synthetic_returns()
    alpha, beta = estimate_alpha_beta(returns["XYZ"].iloc[:250], returns["SPY"].iloc[:250])
    assert beta == pytest.approx(1.2)
    assert alpha == pytest.approx(0.0002)


def test_beta_model_isolates_the_jump():
    returns = synthetic_returns()
    day0 = returns.index[300]
    cars = event_cars(returns, "XYZ", "SPY", day0)
    assert cars["beta"]["[0,+1]"] == pytest.approx(0.05)      # only the jump is abnormal
    assert cars["beta"]["pre[-5,-1]"] == pytest.approx(0.0)
    assert cars["market"]["[0,+1]"] != pytest.approx(0.05)    # beta 1.2 leaks market moves in
    assert cars["market"]["[0,+60]"] is not None
    late = event_cars(returns, "XYZ", "SPY", returns.index[380])
    assert late["market"]["[0,+60]"] is None                  # not enough days after the event


def test_summarize_t_stat_and_repeatable_bootstrap():
    stats = summarize([0.01, 0.03])
    assert stats["mean"] == pytest.approx(0.02)
    assert stats["t"] == pytest.approx(2.0)                   # 0.02 / (0.01414 / sqrt(2))
    assert summarize([0.01, 0.03, -0.02]) == summarize([0.01, 0.03, -0.02])


def test_run_study_maps_day0_and_summarizes():
    returns = synthetic_returns()
    day0 = returns.index[300]
    day_before = returns.index[299]
    events = pd.DataFrame([{
        "accession_number": "acc-1", "ticker": "XYZ", "form": "10-K", "filing_date": day_before,
        "accepted_ny": datetime(day_before.year, day_before.month, day_before.day, 16, 30),
    }])
    study = run_study(events, returns)
    assert len(study) == 2                                    # one row per model
    assert set(study["day0"]) == {day0}                       # after close -> next trading day
    assert set(study["session"]) == {"after close"}
    table = summary_table(study, "beta")
    assert table.loc["[0,+1]", "n"] == 1