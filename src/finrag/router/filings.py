"""Find the filings that belong to a fiscal year: its 10-K plus the 10-Qs inside that year.

A date window like "filed between Jan 2025 and Mar 2026" is a guess, and it is
wrong for companies whose year does not end in December. NVIDIA's FY2025 ends
in January 2025, so that window also catches its FY2026 10-Qs and 10-K.
Asking the filings table directly is exact for every company.
"""
from __future__ import annotations

import psycopg

# A fiscal year's 10-Qs end about 3, 6 and 9 months after the previous year end.
# The 10-K's own period ends 12 months after it. 300 days back from the 10-K's
# period end keeps the three 10-Qs (the first is about 273 days back) and
# leaves out last year's 10-K (about 364 days back).
QUARTERS_WINDOW_DAYS = 300


def fiscal_year_filings(
    conn: psycopg.Connection, tickers: list[str], fiscal_years: list[int]
) -> list[str]:
    """Accession numbers of the 10-K and 10-Qs for each ticker and fiscal year.

    Fiscal year = year of the 10-K's period end (the same rule as everywhere else).
    A year whose 10-K is not filed yet returns nothing for that company.
    """
    rows = conn.execute(
        """
        WITH year_ends AS (
            SELECT f.cik, f.report_date AS year_end
            FROM filings f
            JOIN companies c ON c.cik = f.cik
            WHERE c.ticker = ANY(%s)
              AND f.form = '10-K'
              AND EXTRACT(YEAR FROM f.report_date)::int = ANY(%s)
        )
        SELECT f.accession_number
        FROM filings f
        JOIN year_ends y ON y.cik = f.cik
        WHERE f.report_date > y.year_end - make_interval(days => %s)
          AND f.report_date <= y.year_end
        ORDER BY f.filing_date
        """,
        (tickers, fiscal_years, QUARTERS_WINDOW_DAYS),
    ).fetchall()

    accessions = []
    for (accession,) in rows:
        accessions.append(accession)
    return accessions