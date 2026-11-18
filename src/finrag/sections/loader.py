"""Parse downloaded filings into Item sections and store them in Postgres.

To run :  python -m finrag.sections.loader
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

import psycopg

from finrag.config import get_settings, load_watchlist
from finrag.db.connection import connect
from finrag.sections.html_text import html_to_text
from finrag.sections.items import Section, find_sections, missing_key_items

log = logging.getLogger(__name__)


def filings_to_parse(
    conn: psycopg.Connection, tickers: list[str], force: bool
) -> list[tuple[str, str, str, str, str]]:
    """(accession_number, ticker, form, filing_date, local_path) still to parse."""
    return conn.execute(
        """
        SELECT f.accession_number, c.ticker, f.form, f.filing_date::text, f.local_path
        FROM filings f
        JOIN companies c ON c.cik = f.cik
        WHERE c.ticker = ANY(%s)
          AND (%s OR f.parsed_at IS NULL)
        ORDER BY c.ticker, f.filing_date
        """,
        (tickers, force),
    ).fetchall()


def save_sections(
    conn: psycopg.Connection,
    accession_number: str,
    sections: list[Section],
    text_path: str,
    missing: list[str],
) -> None:
    """Replace this filing's sections. Safe to run again (it deletes first)."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM filing_sections WHERE accession_number = %s", (accession_number,))
        cur.executemany(
            """
            INSERT INTO filing_sections
                (accession_number, part, item, title, char_start, char_end, text)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (accession_number, s.part, s.item, s.title, s.start, s.end, s.text)
                for s in sections
            ],
        )
        cur.execute(
            """
            UPDATE filings
            SET text_path = %s, parsed_at = now(), missing_items = %s
            WHERE accession_number = %s
            """,
            (text_path, missing, accession_number),
        )


def parse_filing(raw_dir: Path, processed_dir: Path, ticker: str, accession: str,
                 form: str, local_path: str) -> tuple[list[Section], str, list[str]]:
    # local_path was written on whatever OS ran the downloader; normalise slashes.
    html = (raw_dir / local_path.replace("\\", "/")).read_text(encoding="utf-8", errors="replace")
    text = html_to_text(html)

    # Save the clean text: char_start / char_end in the database point into it.
    out = processed_dir / ticker / f"{accession}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")

    sections = find_sections(text, form)
    return sections, str(out.relative_to(processed_dir)), missing_key_items(sections, form)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Split downloaded filings into Item sections")
    parser.add_argument("--tickers", nargs="+", help="Override the watchlist tickers")
    parser.add_argument("--force", action="store_true", help="Re-parse filings already parsed")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    settings = get_settings()
    tickers = [t.upper() for t in args.tickers] if args.tickers else load_watchlist().tickers
    raw_dir = settings.data_dir / "raw"
    processed_dir = settings.data_dir / "processed"

    ok = incomplete = failed = 0
    with connect(autocommit=True) as conn:
        todo = filings_to_parse(conn, tickers, args.force)
        log.info("%d filings to parse", len(todo))

        for accession, ticker, form, filing_date, local_path in todo:
            label = f"{ticker} {form} {filing_date}"
            try:
                sections, text_path, missing = parse_filing(
                    raw_dir, processed_dir, ticker, accession, form, local_path
                )
                save_sections(conn, accession, sections, text_path, missing)
            except Exception:
                failed += 1
                log.exception("%s: failed", label)
                continue

            if missing:
                incomplete += 1
                log.warning("%s: %d sections, MISSING %s", label, len(sections), ", ".join(missing))
            else:
                ok += 1
                log.info("%s: %d sections", label, len(sections))

    log.info("Done: %d complete, %d missing key items, %d failed", ok, incomplete, failed)


if __name__ == "__main__":
    main()