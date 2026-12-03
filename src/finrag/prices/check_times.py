"""Check what time zone the stored acceptance times are really in.

EDGAR gives times like "2025-02-26T16:23:45.000Z". The "Z" means UTC, but the
clock time may really be New York time. For an event study this matters a lot:
16:23 New York is after the 4pm close (react next day), while 16:23 UTC is
11:23 New York, during trading (react the same day).

The test uses EDGAR's opening hours, 6:00 to 22:00 New York time:
- if the times were real UTC, nothing could be stamped 06:00-09:59 UTC
  (that is 1am-5am in New York, when EDGAR is closed);
- if the times are really New York time, nothing could be stamped 00:00-03:59.

    python -m finrag.prices.check_times
"""
from __future__ import annotations

import psycopg

from finrag.db.connection import connect

EASTERN_ONLY_HOURS = range(6, 10)   # possible only if the clock time is New York time
UTC_ONLY_HOURS = range(0, 4)        # possible only if the clock time is real UTC


def hour_counts(hours: list[int]) -> dict[int, int]:
    counts = {}
    for hour in hours:
        counts[hour] = counts.get(hour, 0) + 1
    return dict(sorted(counts.items()))


def timezone_verdict(hours: list[int]) -> str:
    eastern_only = 0
    utc_only = 0
    for hour in hours:
        if hour in EASTERN_ONLY_HOURS:
            eastern_only += 1
        if hour in UTC_ONLY_HOURS:
            utc_only += 1

    if eastern_only > 0 and utc_only == 0:
        return "eastern"   # labelled UTC, really New York time
    if utc_only > 0 and eastern_only == 0:
        return "utc"       # the label is right
    return "unclear"


def stored_hours(conn: psycopg.Connection) -> list[int]:
    """Clock hours exactly as EDGAR wrote them (we stored them as UTC)."""
    rows = conn.execute(
        """
        SELECT EXTRACT(HOUR FROM accepted_at AT TIME ZONE 'UTC')::int
        FROM filings
        WHERE form IN ('10-K', '10-Q')
        """
    ).fetchall()
    hours = []
    for (hour,) in rows:
        hours.append(hour)
    return hours


def examples(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        """
        SELECT c.ticker, f.form, f.filing_date,
               to_char(f.accepted_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS as_written
        FROM filings f
        JOIN companies c ON c.cik = f.cik
        WHERE f.form IN ('10-K', '10-Q')
        ORDER BY f.accepted_at DESC
        LIMIT 8
        """
    ).fetchall()


def main() -> None:
    with connect() as conn:
        hours = stored_hours(conn)
        sample = examples(conn)

    print(f"{len(hours)} filings. Clock hour as written by EDGAR -> number of filings:")
    for hour, count in hour_counts(hours).items():
        print(f"  {hour:02d}:00  {'#' * count}  {count}")

    print("\nLatest filings (clock time as written by EDGAR):")
    for ticker, form, filing_date, as_written in sample:
        print(f"  {ticker:5} {form:5} filed {filing_date}  accepted {as_written}")

    verdict = timezone_verdict(hours)
    print()
    if verdict == "eastern":
        print("Verdict: these are New York times labelled as UTC. They need correcting before 6b.")
    elif verdict == "utc":
        print("Verdict: the times really are UTC. No correction needed.")
    else:
        print("Verdict: unclear. Send me this output.")


if __name__ == "__main__":
    main()