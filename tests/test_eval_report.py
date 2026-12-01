from finrag.evaluation.questions import EvalQuestion, Expected
from finrag.evaluation.report import format_retrieval, format_router
from finrag.evaluation.runner import RetrievalRow, run_router

COMPANIES = {"NVDA": "NVIDIA CORP", "AAPL": "Apple Inc."}


def test_router_report_lists_misses():
    questions = [
        EvalQuestion("good", "number", "NVDA revenue FY2025", Expected(["NVDA"], [2025], ["revenue"])),
        EvalQuestion("bad", "text", "Apple risks", Expected(["NVDA"])),
    ]
    report = format_router(run_router(questions, COMPANIES))
    assert "| All three correct | 1/2 (50%) |" in report
    assert "- bad: expected `companies: NVDA; years: any`, got `companies: AAPL; years: any`" in report


def test_retrieval_report_averages_each_setup():
    rows = [
        RetrievalRow("q1", "vector", [False, True], hit=1.0, reciprocal_rank=0.5, precision=1 / 6),
        RetrievalRow("q2", "vector", [False], hit=0.0, reciprocal_rank=0.0, precision=0.0),
        RetrievalRow("q1", "hybrid + router", [True], hit=1.0, reciprocal_rank=1.0, precision=1 / 6),
    ]
    report = format_retrieval(rows)
    assert "| vector | 0.50 | 0.25 | 0.08 |" in report
    assert "| hybrid + router | 1.00 | 1.00 | 0.17 |" in report
    assert "| keyword |" not in report     # setups with no rows are left out