import numpy as np
import pandas as pd
import pytest

from finrag.events.by_change import (
    bootstrap_difference, compare_groups, join, slice_rows, spearman, split_halves, welch_t,
)


def frame(scores, cars, prefix="acc"):
    rows = []
    for number, (score, car) in enumerate(zip(scores, cars)):
        rows.append({"accession_number": f"{prefix}-{number}", "new_share": score, "[0,+5]": car})
    return pd.DataFrame(rows)


def test_split_halves_puts_the_middle_row_low():
    low, high = split_halves(frame([0.3, 0.1, 0.2, 0.5, 0.4], [0] * 5), "new_share")
    assert low["new_share"].tolist() == [0.1, 0.2, 0.3]
    assert high["new_share"].tolist() == [0.4, 0.5]


def test_spearman_uses_order_not_size():
    assert spearman(pd.Series([1, 2, 3, 4]), pd.Series([10, 20, 30, 1000])) == pytest.approx(1.0)
    assert spearman(pd.Series([1, 2, 3, 4]), pd.Series([4, 3, 2, 1])) == pytest.approx(-1.0)


def test_welch_t_and_bootstrap_see_a_clear_difference():
    low = np.array([0.00, 0.01, -0.01, 0.00, 0.01, -0.01])
    high = np.array([0.05, 0.06, 0.04, 0.05, 0.06, 0.04])
    assert welch_t(low, high) == pytest.approx(9.68, abs=0.01)     # 0.05 / sqrt(0.00008/6 + 0.00008/6)
    ci_low, ci_high = bootstrap_difference(low, high)
    assert 0.04 < ci_low < ci_high < 0.06
    assert bootstrap_difference(low, high) == (ci_low, ci_high)    # same seed, same answer


def test_compare_groups_when_big_changes_do_worse():
    scores = [0.05, 0.08, 0.10, 0.12, 0.30, 0.35, 0.40, 0.45]
    cars = [0.02, 0.01, 0.03, 0.02, -0.03, -0.02, -0.04, -0.03]
    result = compare_groups(frame(scores, cars), "[0,+5]")
    assert (result.n_low, result.n_high) == (4, 4)
    assert result.mean_low == pytest.approx(0.02)
    assert result.mean_high == pytest.approx(-0.03)
    assert result.difference == pytest.approx(-0.05)
    assert result.rank_corr < -0.7


def test_join_and_slice_keep_matching_filings_only():
    study = pd.DataFrame([
        {"accession_number": "a", "form": "10-K", "model": "market", "[0,+5]": 0.01},
        {"accession_number": "b", "form": "10-Q", "model": "market", "[0,+5]": 0.02},
        {"accession_number": "c", "form": "10-K", "model": "market", "[0,+5]": 0.03},   # no change row
    ])
    changes = pd.DataFrame([
        {"accession_number": "a", "title": "Risk Factors", "new_share": 0.1, "change_score": 0.01},
        {"accession_number": "a", "title": "Management's Discussion and Analysis", "new_share": 0.3, "change_score": 0.02},
        {"accession_number": "b", "title": "Management's Discussion and Analysis", "new_share": 0.2, "change_score": 0.01},
    ])
    joined = join(study, changes)
    assert len(joined) == 3
    risk = slice_rows(joined, "market", "10-K", "Risk Factors")
    assert risk["accession_number"].tolist() == ["a"]
    mda = slice_rows(joined, "market", None, "Management's Discussion and Analysis")
    assert sorted(mda["accession_number"]) == ["a", "b"]

def test_within_company_score_removes_company_style():
    from finrag.events.by_change import RELATIVE, relative_to_company

    rows = pd.DataFrame([
        {"accession_number": "n1", "ticker": "NVDA", "new_share": 0.60},
        {"accession_number": "n2", "ticker": "NVDA", "new_share": 0.70},
        {"accession_number": "n3", "ticker": "NVDA", "new_share": 0.80},
        {"accession_number": "a1", "ticker": "AMZN", "new_share": 0.10},
        {"accession_number": "a2", "ticker": "AMZN", "new_share": 0.20},
        {"accession_number": "a3", "ticker": "AMZN", "new_share": 0.30},
    ])
    result = relative_to_company(rows)
    assert result[RELATIVE].tolist() == pytest.approx([-0.1, 0.0, 0.1, -0.1, 0.0, 0.1])

    low, high = split_halves(result, RELATIVE)
    assert set(low["ticker"]) == {"AMZN", "NVDA"}         # both companies in each half now
    assert set(high["ticker"]) == {"AMZN", "NVDA"}