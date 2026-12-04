"""Pair each filing section with the same section about one year earlier.

Year-over-year (this Q1 10-Q with last year's Q1 10-Q, this 10-K with last
year's 10-K) keeps seasons out of the comparison: a Q4 10-Q is not compared
with a Q1 one.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# "About one year earlier": the earlier period ended 300 to 430 days before.
MIN_GAP_DAYS = 300
MAX_GAP_DAYS = 430


@dataclass(frozen=True)
class SectionText:
    accession_number: str
    ticker: str
    form: str
    report_date: date      # end of the period the filing covers
    title: str             # "Risk Factors", "Management's Discussion and Analysis"
    text: str


def find_previous(sections: list[SectionText]) -> list[tuple[SectionText, SectionText]]:
    """[(older, newer)] for every section that has a year-earlier match."""
    groups: dict[tuple[str, str, str], list[SectionText]] = {}
    for section in sections:
        key = (section.ticker, section.form, section.title)
        groups.setdefault(key, []).append(section)

    pairs = []
    for group in groups.values():
        group.sort(key=lambda s: s.report_date)
        for newer in group:
            match = None
            for older in group:
                gap = (newer.report_date - older.report_date).days
                if MIN_GAP_DAYS <= gap <= MAX_GAP_DAYS:
                    match = older      # sorted by date, so the last match is the closest
            if match is not None:
                pairs.append((match, newer))
    return pairs