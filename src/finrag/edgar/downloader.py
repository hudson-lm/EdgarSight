"""Download SEC filings and XBRL company facts for the watchlist."""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from finrag.config import get_settings, load_watchlist
from finrag.edgar.client import (
    ARCHIVE_URL,
    COMPANY_FACTS_URL,
    SUBMISSIONS_URL,
    SUBMISSIONS_PAGE_URL,
    TICKERS_URL,
    EdgarClient,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Company:
    ticker: str
    cik: int
    name: str


@dataclass(frozen=True)
class FilingRef:
    ticker: str
    cik: int
    accession_number: str
    form: str
    filing_date: str
    report_date: str
    acceptance_datetime: str
    primary_document: str

    @property
    def url(self) -> str:
        return ARCHIVE_URL.format(
            cik=self.cik,
            accession_nodash=self.accession_number.replace("-", ""),
            document=self.primary_document,
        )

    @property
    def local_filename(self) -> str:
        suffix = Path(self.primary_document).suffix or ".htm"
        return f"{self.form}_{self.filing_date}_{self.accession_number}{suffix}"


def write_atomic(path: Path, data: bytes) -> None:
    """Write to a temp file first, then rename, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def write_json(path: Path, obj: Any) -> None:
    write_atomic(path, json.dumps(obj, indent=2).encode("utf-8"))


def load_ticker_map(client: EdgarClient) -> dict[str, Company]:
    data = client.get_json(TICKERS_URL)
    companies = {}
    for row in data.values():
        ticker = row["ticker"].upper()
        companies[ticker] = Company(ticker, int(row["cik_str"]), row["title"])
    return companies

def filing_blocks(
    client: EdgarClient, submissions: dict[str, Any], start_year: int
) -> list[dict[str, Any]]:
    """Return every block of filings we need, newest first.

    submissions.json only holds the most recent filings (about 1,000) in its
    "recent" block. Companies that file a lot (many insider-trading forms, for
    example) push their older 10-Ks and 10-Qs out of that block. Those are
    listed in "files": extra pages we have to download separately.
    """
    blocks = [submissions["filings"]["recent"]]

    for page in submissions["filings"].get("files", []):
        last_year_in_page = int(page["filingTo"][:4])
        if last_year_in_page < start_year:
            continue  # this page only has filings older than we want
        url = SUBMISSIONS_PAGE_URL.format(name=page["name"])
        blocks.append(client.get_json(url))

    return blocks


def select_filings(
    company: Company,
    blocks: list[dict[str, Any]],
    forms: list[str],
    start_year: int,
) -> list[FilingRef]:
    """Pick the filings we want from one or more blocks of the submissions data.

    The SEC stores each block as parallel arrays: block["form"][i] belongs to
    block["filingDate"][i], block["accessionNumber"][i], and so on.
    """
    wanted = set(forms)
    selected = []
    seen = set()

    for block in blocks:
        for i, form in enumerate(block["form"]):
            if form not in wanted:
                continue
            filing_date = block["filingDate"][i]
            if int(filing_date[:4]) < start_year:
                continue
            primary_document = block["primaryDocument"][i]
            if not primary_document:
                continue
            accession = block["accessionNumber"][i]
            if accession in seen:
                continue  # just in case two blocks overlap
            seen.add(accession)

            selected.append(
                FilingRef(
                    ticker=company.ticker,
                    cik=company.cik,
                    accession_number=accession,
                    form=form,
                    filing_date=filing_date,
                    report_date=block["reportDate"][i],
                    acceptance_datetime=block["acceptanceDateTime"][i],
                    primary_document=primary_document,
                )
            )
    return selected

def download_company(
    client: EdgarClient,
    company: Company,
    forms: list[str],
    start_year: int,
    raw_dir: Path,
    skip_filings: bool = False,
) -> None:
    company_dir = raw_dir / company.ticker
    log.info("== %s (CIK %s) %s", company.ticker, company.cik, company.name)

    # These two files change over time, so we always refresh them.
    submissions = client.get_json(SUBMISSIONS_URL.format(cik=company.cik))
    write_json(company_dir / "submissions.json", submissions)

    facts = client.get_json(COMPANY_FACTS_URL.format(cik=company.cik))
    write_json(company_dir / "companyfacts.json", facts)
    log.info("Saved submissions.json and companyfacts.json")

    blocks = filing_blocks(client, submissions, start_year)
    filings = select_filings(company, blocks, forms, start_year)
    log.info("Found %d filings matching %s since %d", len(filings), forms, start_year)

    manifest = []
    downloaded = skipped = 0
    for filing in filings:
        path = company_dir / "filings" / filing.local_filename

        if not skip_filings:
            # A filed document never changes, so skip it if we already have it.
            if path.exists():
                skipped += 1
            else:
                write_atomic(path, client.get_bytes(filing.url))
                downloaded += 1

        entry = asdict(filing)
        entry["url"] = filing.url
        entry["local_path"] = str(path.relative_to(raw_dir))
        manifest.append(entry)

    write_json(company_dir / "filings_manifest.json", manifest)
    log.info("Filings: %d downloaded, %d already on disk", downloaded, skipped)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download SEC data for the watchlist")
    parser.add_argument("--tickers", nargs="+", help="Override the watchlist tickers")
    parser.add_argument(
        "--skip-filings",
        action="store_true",
        help="Only download submissions and XBRL facts, not the filing documents",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    settings = get_settings()
    watchlist = load_watchlist()
    tickers = [t.upper() for t in args.tickers] if args.tickers else watchlist.tickers

    client = EdgarClient(settings.sec_user_agent)
    ticker_map = load_ticker_map(client)
    raw_dir = settings.data_dir / "raw"

    for ticker in tickers:
        company = ticker_map.get(ticker)
        if company is None:
            log.error("Ticker %s not found in the SEC ticker list, skipping", ticker)
            continue
        try:
            download_company(
                client, company, watchlist.forms, watchlist.start_year, raw_dir,
                skip_filings=args.skip_filings,
            )
        except Exception:
            # One bad company should not stop the whole run.
            log.exception("Failed to download %s", ticker)


if __name__ == "__main__":
    main()