from datetime import date

from finrag.router.facts import YearValue, concepts_needed, facts_from_values
from finrag.router.plan import QueryPlan


def year(value: float, y: int) -> YearValue:
    return YearValue(value, date(y, 1, 26), date(y, 2, 26))


VALUES = {
    ("NVDA", "revenue"): {2024: year(60.922e9, 2024), 2025: year(130.497e9, 2025)},
    ("NVDA", "gross_profit"): {2024: year(44.301e9, 2024), 2025: year(97.858e9, 2025)},
}


def test_concepts_needed_expands_ratios():
    assert concepts_needed(["gross_margin", "revenue"]) == ["gross_profit", "revenue"]


def test_revenue_fact_with_growth():
    plan = QueryPlan(tickers=["NVDA"], fiscal_years=[2025], metrics=["revenue"])
    fact = facts_from_values(VALUES, plan)[0]
    assert "FY2025" in fact.text
    assert "$130.50 billion" in fact.text
    assert "FY2024: $60.92 billion" in fact.text
    assert "Change: +$69.58 billion (+114.2%)" in fact.text


def test_margin_is_calculated_and_change_in_points():
    plan = QueryPlan(tickers=["NVDA"], fiscal_years=[2025], metrics=["gross_margin"])
    fact = facts_from_values(VALUES, plan)[0]
    assert "75.0%" in fact.text            # 97.858 / 130.497
    assert "72.7%" in fact.text            # 44.301 / 60.922
    assert "+2.3 percentage points" in fact.text


def test_latest_year_when_none_asked():
    plan = QueryPlan(tickers=["NVDA"], metrics=["revenue"])
    assert facts_from_values(VALUES, plan)[0].fiscal_year == 2025


def test_missing_year_is_reported_not_invented():
    plan = QueryPlan(tickers=["NVDA"], fiscal_years=[2030], metrics=["revenue"])
    fact = facts_from_values(VALUES, plan)[0]
    assert fact.text == "NVDA revenue: no data for FY2030 (latest available is FY2025)."
    assert not fact.available


def test_consecutive_years_are_not_repeated():
    plan = QueryPlan(tickers=["NVDA"], fiscal_years=[2024, 2025], metrics=["revenue"])
    facts = facts_from_values(VALUES, plan)
    assert len(facts) == 1                       # FY2025 already shows FY2024
    assert "FY2024: $60.92 billion" in facts[0].text