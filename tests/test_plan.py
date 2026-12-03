from datetime import date

from finrag.router.plan import filters_from_plan, plan_question
from finrag.search.filters import SearchFilters

COMPANIES = {
    "AAPL": "Apple Inc.",
    "AMZN": "AMAZON COM INC",
    "GOOGL": "Alphabet Inc.",
    "NVDA": "NVIDIA CORP",
}


def test_number_question():
    plan = plan_question("What was NVDA's revenue growth in FY2025?", COMPANIES)
    assert plan.tickers == ["NVDA"]
    assert plan.fiscal_years == [2025]
    assert plan.metrics == ["revenue"]
    assert plan.wants_growth
    assert plan.is_number_question


def test_company_names_and_aliases():
    plan = plan_question("Compare Amazon and Google on gross margin", COMPANIES)
    assert plan.tickers == ["AMZN", "GOOGL"]
    assert plan.metrics == ["gross_margin"]


def test_earnings_per_share_is_not_also_net_income():
    plan = plan_question("Apple earnings per share in fiscal year 2024", COMPANIES)
    assert plan.metrics == ["eps_diluted"]
    assert plan.fiscal_years == [2024]


def test_short_fiscal_year():
    assert plan_question("NVIDIA free cash flow FY25", COMPANIES).fiscal_years == [2025]


def test_text_question_has_no_metrics():
    plan = plan_question("What supply chain risks does Apple describe?", COMPANIES)
    assert plan.tickers == ["AAPL"]
    assert plan.metrics == []
    assert not plan.is_number_question


def test_filters_from_plan_uses_year_window_and_mdna():
    plan = plan_question("NVDA revenue in FY2025", COMPANIES)
    filters = filters_from_plan(plan, SearchFilters())
    assert filters.tickers == ["NVDA"]
    assert filters.filed_from == date(2025, 1, 1)
    assert filters.filed_to == date(2026, 3, 31)
    assert filters.sections == ["Management's Discussion and Analysis"]


def test_command_line_filters_win():
    plan = plan_question("NVDA revenue in FY2025", COMPANIES)
    filters = filters_from_plan(plan, SearchFilters(tickers=["AAPL"], filed_from=date(2020, 1, 1)))
    assert filters.tickers == ["AAPL"]
    assert filters.filed_from == date(2020, 1, 1)

def test_year_filings_replace_the_date_window():
    plan = plan_question("NVDA revenue in FY2025", COMPANIES)
    filters = filters_from_plan(plan, SearchFilters(), year_filings=["acc-10q-1", "acc-10k"])
    assert filters.accessions == ["acc-10q-1", "acc-10k"]
    assert filters.filed_from is None
    assert filters.filed_to is None

def test_sales_in_a_text_question_is_not_revenue():
    plan = plan_question("How does NVIDIA describe US export restrictions on sales to China?", COMPANIES)
    assert plan.metrics == []
    assert not plan.is_number_question


def test_sales_still_counts_when_a_figure_is_asked():
    assert plan_question("Apple sales in 2024", COMPANIES).metrics == ["revenue"]
    assert plan_question("What were Amazon's sales?", COMPANIES).metrics == ["revenue"]
    assert plan_question("Did Meta's profit grow?", COMPANIES).metrics == ["net_income"]