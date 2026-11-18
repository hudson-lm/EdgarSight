from finrag.edgar.downloader import Company, select_filings

APPLE = Company(ticker="AAPL", cik=320193, name="Apple Inc.")

FAKE_SUBMISSIONS = {
    "filings": {
        "recent": {
            "accessionNumber": ["0000320193-25-000079", "0000320193-25-000070", "0000320193-20-000096"],
            "form": ["10-K", "8-K", "10-K"],
            "filingDate": ["2025-10-31", "2025-10-30", "2020-10-30"],
            "reportDate": ["2025-09-27", "2025-10-30", "2020-09-26"],
            "acceptanceDateTime": [
                "2025-10-31T06:01:26.000Z",
                "2025-10-30T16:30:00.000Z",
                "2020-10-29T18:06:25.000Z",
            ],
            "primaryDocument": ["aapl-20250927.htm", "aapl-8k.htm", "aapl-20200926.htm"],
        }
    }
}


def test_filters_by_form_and_year():
    filings = select_filings(APPLE, FAKE_SUBMISSIONS, forms=["10-K"], start_year=2021)
    assert len(filings) == 1
    assert filings[0].form == "10-K"
    assert filings[0].filing_date == "2025-10-31"


def test_builds_archive_url():
    filing = select_filings(APPLE, FAKE_SUBMISSIONS, forms=["10-K"], start_year=2021)[0]
    assert filing.url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000079/aapl-20250927.htm"
    )


def test_local_filename():
    filing = select_filings(APPLE, FAKE_SUBMISSIONS, forms=["10-K"], start_year=2021)[0]
    assert filing.local_filename == "10-K_2025-10-31_0000320193-25-000079.htm"