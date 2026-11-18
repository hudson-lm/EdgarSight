from finrag.edgar.downloader import Company, filing_blocks, select_filings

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

RECENT_BLOCK = FAKE_SUBMISSIONS["filings"]["recent"]


def test_filters_by_form_and_year():
    filings = select_filings(APPLE, [RECENT_BLOCK], forms=["10-K"], start_year=2021)
    assert len(filings) == 1
    assert filings[0].form == "10-K"
    assert filings[0].filing_date == "2025-10-31"


def test_builds_archive_url():
    filing = select_filings(APPLE, [RECENT_BLOCK], forms=["10-K"], start_year=2021)[0]
    assert filing.url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000079/aapl-20250927.htm"
    )


def test_local_filename():
    filing = select_filings(APPLE, [RECENT_BLOCK], forms=["10-K"], start_year=2021)[0]
    assert filing.local_filename == "10-K_2025-10-31_0000320193-25-000079.htm"

# ---------------------------------------------------------------------------------------

OLDER_PAGE = {
    "accessionNumber": ["0000320193-22-000108", "0000320193-22-000070"],
    "form": ["10-K", "4"],
    "filingDate": ["2022-10-28", "2022-07-29"],
    "reportDate": ["2022-09-24", ""],
    "acceptanceDateTime": ["2022-10-27T18:01:14.000Z", "2022-07-29T16:30:00.000Z"],
    "primaryDocument": ["aapl-20220924.htm", "form4.xml"],
}


def test_combines_recent_block_with_older_page():
    blocks = [RECENT_BLOCK, OLDER_PAGE]
    filings = select_filings(APPLE, blocks, forms=["10-K"], start_year=2021)
    assert [f.filing_date for f in filings] == ["2025-10-31", "2022-10-28"]


class FakeClient:
    def __init__(self):
        self.urls = []

    def get_json(self, url):
        self.urls.append(url)
        return OLDER_PAGE


def test_filing_blocks_only_fetches_pages_in_range():
    submissions = {
        "filings": {
            "recent": RECENT_BLOCK,
            "files": [
                {"name": "CIK0000320193-submissions-001.json", "filingFrom": "2019-01-01", "filingTo": "2022-12-31"},
                {"name": "CIK0000320193-submissions-002.json", "filingFrom": "1994-01-01", "filingTo": "2018-12-31"},
            ],
        }
    }
    client = FakeClient()
    blocks = filing_blocks(client, submissions, start_year=2021)
    assert len(blocks) == 2
    assert client.urls == ["https://data.sec.gov/submissions/CIK0000320193-submissions-001.json"]