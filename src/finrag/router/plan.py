"""Read a question and work out what it asks for: which companies, which years, which numbers.

No AI involved: plain word matching. That makes it fast, predictable and easy
to test, which matters because everything after this step depends on it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from finrag.search.filters import SearchFilters

# Names people use that are not in the SEC company name.
EXTRA_ALIASES = {
    "google": "GOOGL",
    "facebook": "META",
}

# Phrase -> concept. Longer phrases come first, so "earnings per share" is
# matched before "earnings", and "gross profit" before "profit".
METRIC_PHRASES = [
    ("earnings per share", "eps_diluted"),
    ("eps", "eps_diluted"),
    ("free cash flow", "free_cash_flow"),
    ("fcf", "free_cash_flow"),
    ("operating cash flow", "operating_cash_flow"),
    ("cash flow from operations", "operating_cash_flow"),
    ("gross margin", "gross_margin"),
    ("operating margin", "operating_margin"),
    ("net margin", "net_margin"),
    ("profit margin", "net_margin"),
    ("gross profit", "gross_profit"),
    ("operating income", "operating_income"),
    ("net income", "net_income"),
    ("profit", "net_income"),
    ("earnings", "net_income"),
    ("research and development", "rnd_expense"),
    ("r&d", "rnd_expense"),
    ("capital expenditure", "capex"),
    ("capex", "capex"),
    ("total assets", "total_assets"),
    ("total liabilities", "total_liabilities"),
    ("shareholders' equity", "stockholders_equity"),
    ("stockholders' equity", "stockholders_equity"),
    ("revenue", "revenue"),
    ("sales", "revenue"),
]

GROWTH_WORDS = {
    "growth", "grow", "grew", "increase", "increased", "decrease", "decreased",
    "decline", "declined", "change", "changed", "yoy", "compared",
}

AMBIGUOUS_PHRASES = {"sales", "profit", "earnings"}
FIGURE_PHRASES = ["how much", "how many", "what was", "what were"]

FY_SHORT = re.compile(r"\bfy\s?'?(\d{2}|\d{4})\b", re.IGNORECASE)        # FY2025, FY 25, FY'25
FISCAL_YEAR = re.compile(r"\bfiscal\s+(?:year\s+)?(\d{4})\b", re.IGNORECASE)  # fiscal year 2025
PLAIN_YEAR = re.compile(r"\b(20\d{2})\b")                                  # 2025


@dataclass(frozen=True)
class QueryPlan:
    tickers: list[str] = field(default_factory=list)
    fiscal_years: list[int] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)
    wants_growth: bool = False

    @property
    def is_number_question(self) -> bool:
        return bool(self.tickers) and bool(self.metrics)

    def describe(self) -> str:
        parts = []
        parts.append("companies: " + (", ".join(self.tickers) or "any"))
        years = []
        for year in self.fiscal_years:
            years.append(f"FY{year}")
        parts.append("years: " + (", ".join(years) or "any"))
        if self.metrics:
            parts.append("numbers: " + ", ".join(self.metrics))
        if self.wants_growth:
            parts.append("with growth")
        return "; ".join(parts)


def company_aliases(companies: dict[str, str]) -> dict[str, str]:
    """Map lowercase words to tickers: "nvda" and "nvidia" -> "NVDA".

    companies is {ticker: SEC name}, e.g. {"AMZN": "AMAZON COM INC"}.
    """
    aliases = {}
    for ticker, name in companies.items():
        aliases[ticker.lower()] = ticker
        first_word = name.split()[0].lower().strip(",.")
        first_word = first_word.removesuffix(".com")   # "amazon.com" -> "amazon"
        aliases[first_word] = ticker
    for alias, ticker in EXTRA_ALIASES.items():
        if ticker in companies:
            aliases[alias] = ticker
    return aliases


def find_tickers(question: str, companies: dict[str, str]) -> list[str]:
    aliases = company_aliases(companies)
    found = []
    # "NVDA's" becomes the words "nvda" and "s", so possessives still match.
    for word in re.findall(r"[a-z0-9]+", question.lower()):
        ticker = aliases.get(word)
        if ticker and ticker not in found:
            found.append(ticker)
    return found


def find_fiscal_years(question: str) -> list[int]:
    years = set()
    for match in FY_SHORT.finditer(question):
        value = int(match.group(1))
        if value < 100:
            value += 2000          # FY25 -> 2025
        years.add(value)
    for match in FISCAL_YEAR.finditer(question):
        years.add(int(match.group(1)))
    for match in PLAIN_YEAR.finditer(question):
        years.add(int(match.group(1)))
    return sorted(years)

def asks_for_a_figure(question: str) -> bool:
    if find_fiscal_years(question):
        return True
    if wants_growth(question):
        return True
    text = question.lower()
    for phrase in FIGURE_PHRASES:
        if phrase in text:
            return True
    return False

def find_metrics(question: str) -> list[str]:
    text = question.lower()
    figure_wanted = asks_for_a_figure(question)
    found = []
    for phrase, concept in METRIC_PHRASES:
        if phrase in AMBIGUOUS_PHRASES and not figure_wanted:
            continue   # "sales to China" is not a revenue question
        pattern = re.compile(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])")
        if pattern.search(text):
            if concept not in found:
                found.append(concept)
            # Blank out the phrase, so "earnings" inside "earnings per share"
            # is not matched a second time as net income.
            text = pattern.sub(" ", text)
    return found


def wants_growth(question: str) -> bool:
    words = set(re.findall(r"[a-z]+", question.lower()))
    if "year over year" in question.lower():
        return True
    return bool(words & GROWTH_WORDS)

def search_text(question: str, plan: QueryPlan, companies: dict[str, str]) -> str:
    """The question without the company names that the filters already cover.

    Postgres keyword ranking does not know which words are rare. In
    "nvidia vera rubin", "nvidia" appears in thousands of NVIDIA chunks and
    drowns out "rubin". Once the search is filtered to NVDA, the name adds
    nothing, so it is dropped. The LLM still sees the full question.
    """
    if not plan.tickers:
        return question

    aliases = company_aliases(companies)
    kept = []
    for word in question.split():
        core = word.lower()
        core = core.removesuffix("'s").removesuffix("\u2019s")   # NVIDIA's -> nvidia
        core = re.sub(r"[^a-z0-9]", "", core)                    # strip punctuation
        if aliases.get(core) in plan.tickers:
            continue
        kept.append(word)

    if not kept:
        return question   # the question was only a company name
    return " ".join(kept)


def plan_question(question: str, companies: dict[str, str]) -> QueryPlan:
    return QueryPlan(
        tickers=find_tickers(question, companies),
        fiscal_years=find_fiscal_years(question),
        metrics=find_metrics(question),
        wants_growth=wants_growth(question),
    )


def filters_from_plan(
    plan: QueryPlan, given: SearchFilters, year_filings: list[str] | None = None
) -> SearchFilters:
    """Search filters for the text part of the answer.

    Filters typed on the command line always win. Otherwise the plan's companies
    are used, and a fiscal year limits the search to that year's filings
    (year_filings, looked up by router/filings.py). If that year's 10-K is not
    in the database yet, a date window is used instead: a company files its
    annual report within a few months after the year ends, so between January
    of that year and March of the next.
    """
    tickers = given.tickers or plan.tickers
    filed_from = given.filed_from
    filed_to = given.filed_to
    accessions = given.accessions

    dates_given = filed_from is not None or filed_to is not None
    if not dates_given and not accessions and plan.fiscal_years:
        if year_filings:
            accessions = year_filings
        else:
            filed_from = date(min(plan.fiscal_years), 1, 1)
            filed_to = date(max(plan.fiscal_years) + 1, 3, 31)

    sections = given.sections
    if not sections and plan.is_number_question:
        # The explanation of the numbers lives in MD&A.
        sections = ["Management's Discussion and Analysis"]

    return SearchFilters(
        tickers=tickers,
        forms=given.forms,
        sections=sections,
        filed_from=filed_from,
        filed_to=filed_to,
        accessions=accessions,
    )