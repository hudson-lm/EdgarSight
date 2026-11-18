"""Load downloaded SEC data (companies, filings, XBRL facts) into Postgres.

To run:  python -m finrag.xbrl.loader
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import psycopg
import yaml

from finrag.config import PROJECT_ROOT, get_settings, load_watchlist
from finrag.db.connection import connect
from finrag.xbrl.parser import iter_facts

log = logging.getLogger(__name__)

CONCEPTS_FILE = PROJECT_ROOT / "config" / "concepts.yaml"
SPLITS_FILE = PROJECT_ROOT / "config" / "splits.yaml"

FACT_COLUMNS = (
    "cik, taxonomy, tag, unit, period_start, period_end, value, accession_number, "
    "fiscal_year, fiscal_period, form, filed_date, frame"
)


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_concept_map(conn: psycopg.Connection, path: Path = CONCEPTS_FILE) -> int:
    """Replace the concept_map table with the contents of concepts.yaml."""
    with open(path, encoding="utf-8") as f:
        concepts: dict[str, list[str]] = yaml.safe_load(f)

    rows = [
        (concept, "us-gaap", tag, priority)
        for concept, tags in concepts.items()
        for priority, tag in enumerate(tags, start=1)
    ]

    with conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE concept_map")
        cur.executemany(
            "INSERT INTO concept_map (concept, taxonomy, tag, priority) VALUES (%s, %s, %s, %s)",
            rows,
        )
    return len(rows)

def read_splits(path: Path = SPLITS_FILE) -> list[tuple[str, Any, float]]:
    """Return (ticker, split_date, ratio) rows from splits.yaml."""
    with open(path, encoding="utf-8") as f:
        raw: dict[str, list[dict[str, Any]]] = yaml.safe_load(f) or {}
    return [
        (ticker.upper(), split["date"], float(split["ratio"]))
        for ticker, splits in raw.items()
        for split in splits
    ]


def load_splits(conn: psycopg.Connection, path: Path = SPLITS_FILE) -> int:
    """Replace the stock_splits table with the contents of splits.yaml.

    Runs after the companies are loaded, because each split is linked to a
    company by CIK. Splits for tickers not in the database are skipped.
    """
    rows = read_splits(path)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE stock_splits")
        cur.executemany(
            """
            INSERT INTO stock_splits (cik, split_date, ratio)
            SELECT cik, %s, %s FROM companies WHERE ticker = %s
            """,
            [(split_date, ratio, ticker) for ticker, split_date, ratio in rows],
        )
        cur.execute("SELECT count(*) FROM stock_splits")
        return cur.fetchone()[0]


def upsert_company(conn: psycopg.Connection, ticker: str, submissions: dict[str, Any]) -> int:
    cik = int(submissions["cik"])
    conn.execute(
        """
        INSERT INTO companies (cik, ticker, name, sic, sic_description, fiscal_year_end)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (cik) DO UPDATE SET
            ticker          = EXCLUDED.ticker,
            name            = EXCLUDED.name,
            sic             = EXCLUDED.sic,
            sic_description = EXCLUDED.sic_description,
            fiscal_year_end = EXCLUDED.fiscal_year_end,
            updated_at      = now()
        """,
        (
            cik,
            ticker,
            submissions["name"],
            submissions.get("sic") or None,
            submissions.get("sicDescription") or None,
            submissions.get("fiscalYearEnd") or None,
        ),
    )
    return cik


def upsert_filings(conn: psycopg.Connection, manifest: list[dict[str, Any]]) -> int:
    rows = [
        (
            f["accession_number"],
            f["cik"],
            f["form"],
            f["filing_date"],
            f["report_date"] or None,  # the SEC sometimes leaves this empty
            f["acceptance_datetime"],
            f["primary_document"],
            f["url"],
            f["local_path"],
        )
        for f in manifest
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO filings (accession_number, cik, form, filing_date, report_date,
                                 accepted_at, primary_document, url, local_path)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (accession_number) DO UPDATE SET local_path = EXCLUDED.local_path
            """,
            rows,
        )
    return len(rows)


def load_facts(conn: psycopg.Connection, companyfacts: dict[str, Any]) -> tuple[int, int]:
    total = 0
    with conn.cursor() as cur:
        cur.execute(
            f"CREATE TEMP TABLE staging_facts ON COMMIT DROP AS "
            f"SELECT {FACT_COLUMNS} FROM financial_facts WITH NO DATA"
        )

        with cur.copy(f"COPY staging_facts ({FACT_COLUMNS}) FROM STDIN") as copy:
            for fact in iter_facts(companyfacts):
                copy.write_row(fact.as_tuple())
                total += 1

        cur.execute(
            f"INSERT INTO financial_facts ({FACT_COLUMNS}) "
            f"SELECT {FACT_COLUMNS} FROM staging_facts "
            f"ON CONFLICT DO NOTHING"
        )
        inserted = cur.rowcount

    return total, inserted


def load_company(conn: psycopg.Connection, ticker: str, company_dir: Path) -> None:
    submissions = read_json(company_dir / "submissions.json")
    manifest = read_json(company_dir / "filings_manifest.json")
    companyfacts = read_json(company_dir / "companyfacts.json")

    # One transaction per company: either everything for this ticker is saved, or nothing.
    with conn.transaction():
        upsert_company(conn, ticker, submissions)
        n_filings = upsert_filings(conn, manifest)
        total, inserted = load_facts(conn, companyfacts)

    log.info(
        "%s: %d filings, %d facts read, %d new facts inserted",
        ticker, n_filings, total, inserted,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load downloaded SEC data into Postgres")
    parser.add_argument("--tickers", nargs="+", help="Override the watchlist tickers")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    settings = get_settings()
    tickers = [t.upper() for t in args.tickers] if args.tickers else load_watchlist().tickers
    raw_dir = settings.data_dir / "raw"

    with connect(autocommit=True) as conn:
        n = load_concept_map(conn)
        log.info("Loaded %d concept mappings", n)

        for ticker in tickers:
            company_dir = raw_dir / ticker
            if not company_dir.exists():
                log.error("%s: no data in %s, run the downloader first", ticker, company_dir)
                continue
            try:
                load_company(conn, ticker, company_dir)
            except Exception:
                log.exception("%s: failed to load", ticker)

        n = load_splits(conn)
        log.info("Loaded %d stock splits", n)

if __name__ == "__main__":
    main()