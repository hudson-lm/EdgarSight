"""Optional filters (ticker, form, dates, section) turned into a safe SQL WHERE clause."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class SearchFilters:
    tickers: list[str] = field(default_factory=list)   # e.g. ["AAPL", "MSFT"]
    forms: list[str] = field(default_factory=list)     # e.g. ["10-K"]
    sections: list[str] = field(default_factory=list)  # section titles, e.g. ["Risk Factors"]
    filed_from: date | None = None                     # filing_date >= this
    filed_to: date | None = None                       # filing_date <= this
    accessions: list[str] = field(default_factory=list) # only these filings (accession numbers)


def build_where(filters: SearchFilters) -> tuple[str, list]:
    clauses = []
    params: list = []

    if filters.tickers:
        clauses.append("c.ticker = ANY(%s)")
        upper = []
        for ticker in filters.tickers:
            upper.append(ticker.upper())
        params.append(upper)

    if filters.forms:
        clauses.append("f.form = ANY(%s)")
        params.append(list(filters.forms))

    if filters.sections:
        # Titles are the same across 10-K and 10-Q ("Risk Factors" is Item 1A
        # in a 10-K but Part II Item 1A in a 10-Q), so filter on the title.
        clauses.append("s.title = ANY(%s)")
        params.append(list(filters.sections))

    if filters.filed_from:
        clauses.append("f.filing_date >= %s")
        params.append(filters.filed_from)

    if filters.filed_to:
        clauses.append("f.filing_date <= %s")
        params.append(filters.filed_to)

    if filters.accessions:
        clauses.append("f.accession_number = ANY(%s)")
        params.append(list(filters.accessions))

    if not clauses:
        return "TRUE", []
    return " AND ".join(clauses), params