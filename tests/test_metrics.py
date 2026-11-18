import math

import pandas as pd
import pytest

from finrag.dashboard.metrics import add_metrics, derived_concepts, to_wide

LONG = pd.DataFrame(
    [
        # fy, concept, value, is_derived
        (2024, "revenue", 100.0, False),
        (2024, "gross_profit", 40.0, True),
        (2024, "net_income", 10.0, False),
        (2024, "operating_cash_flow", 30.0, False),
        (2024, "capex", 12.0, False),
        (2025, "revenue", 120.0, False),
        (2025, "gross_profit", 54.0, True),
        (2025, "net_income", 18.0, False),
    ],
    columns=["fy", "concept", "value", "is_derived"],
)


def test_to_wide_has_one_row_per_year():
    wide = to_wide(LONG)
    assert list(wide.index) == [2024, 2025]
    assert wide.loc[2025, "revenue"] == 120.0


def test_margins_and_growth():
    df = add_metrics(to_wide(LONG))
    # Floats are never exact (0.2 can come out as 0.19999999999999996),
    # so compare with pytest.approx instead of ==.
    assert df.loc[2024, "gross_margin"] == pytest.approx(0.4)
    assert df.loc[2025, "net_margin"] == pytest.approx(0.15)
    assert df.loc[2025, "revenue_growth"] == pytest.approx(0.2)
    assert df.loc[2024, "free_cash_flow"] == pytest.approx(18.0)


def test_missing_concept_gives_nan_not_error():
    df = add_metrics(to_wide(LONG))
    # operating_income is never reported in LONG
    assert math.isnan(df.loc[2024, "operating_margin"])
    # capex missing in 2025, so free cash flow is unknown, not wrong
    assert math.isnan(df.loc[2025, "free_cash_flow"])


def test_derived_concepts():
    assert derived_concepts(LONG) == ["gross_profit"]