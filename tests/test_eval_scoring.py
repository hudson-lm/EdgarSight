from finrag.answer.pipeline import Answer
from finrag.evaluation.questions import Expected, Relevant
from finrag.evaluation.scoring import (
    has_keyword, hit_at_k, is_relevant, pass_rates, precision_at_k, reciprocal_rank,
    score_answer, score_plan,
)
from finrag.router.facts import Fact
from finrag.router.plan import QueryPlan
from tests.helpers import make_result


def make_answer(found=True, cited=None, cited_facts=None, facts=None, unverified=None) -> Answer:
    return Answer(
        question="q", text="text", sources=[], cited=cited or [], invalid_citations=[],
        found=found, model="fake", seconds=1.0, facts=facts or [],
        cited_facts=cited_facts or [], unverified_numbers=unverified or [],
    )


def test_score_plan_ignores_order():
    plan = QueryPlan(tickers=["MSFT", "AAPL"], fiscal_years=[2025], metrics=["gross_margin"])
    expect = Expected(tickers=["AAPL", "MSFT"], fiscal_years=[2025], metrics=["gross_margin"])
    assert score_plan(plan, expect) == {"tickers": True, "fiscal_years": True, "metrics": True}


def test_keywords_must_start_a_word():
    assert has_keyword("New tariffs were announced", ["tariff"])
    assert not has_keyword("Changes in laws may hurt us", ["AWS"])


def test_relevance_needs_every_set_field():
    result = make_result(1, "Export controls limit sales to China.", ticker="NVDA")
    assert is_relevant(result, Relevant(tickers=["NVDA"], keywords=["export"]))
    assert not is_relevant(result, Relevant(tickers=["AAPL"], keywords=["export"]))
    assert not is_relevant(result, Relevant(tickers=["NVDA"], sections=["Business"]))


def test_rank_metrics():
    flags = [False, True, False, True, False, False]
    assert hit_at_k(flags) == 1.0
    assert reciprocal_rank(flags) == 0.5
    assert precision_at_k(flags) == 2 / 6
    assert reciprocal_rank([False, False]) == 0.0


def test_refusal_scoring():
    assert score_answer("refusal", make_answer(found=False)) == {"refused_correctly": True}
    assert score_answer("refusal", make_answer(found=True)) == {"refused_correctly": False}


def test_number_answer_must_cite_every_available_fact():
    facts = [
        Fact("AAPL", "gross_margin", 2025, "AAPL ..."),
        Fact("MSFT", "gross_margin", 2025, "MSFT ..."),
        Fact("MSFT", "gross_margin", 2030, "no data", available=False),
    ]
    good = score_answer("number", make_answer(cited_facts=[1, 2], facts=facts))
    assert good == {"answered": True, "citations_valid": True, "numbers_verified": True, "facts_cited": True}

    missing = score_answer("number", make_answer(cited_facts=[1], facts=facts, unverified=["99"]))
    assert missing["facts_cited"] is False
    assert missing["numbers_verified"] is False


def test_wrong_refusal_skips_the_other_checks():
    checks = score_answer("text", make_answer(found=False))
    assert checks["answered"] is False
    assert checks["citations_valid"] is None


def test_pass_rates_skip_checks_that_do_not_apply():
    rows = [{"answered": True, "facts_cited": None}, {"answered": False, "facts_cited": True}]
    assert pass_rates(rows) == {"answered": (1, 2), "facts_cited": (1, 1)}