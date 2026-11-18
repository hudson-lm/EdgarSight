from __future__ import annotations

import logging
import time
from typing import Any

import requests

log = logging.getLogger(__name__)

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_PAGE_URL = "https://data.sec.gov/submissions/{name}"
COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{document}"

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class EdgarClient:
    MAX_REQUESTS_PER_SECOND = 8

    def __init__(self, user_agent: str, max_retries: int = 3, timeout: float = 30.0):
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
        )
        self.max_retries = max_retries
        self.timeout = timeout
        self._min_interval = 1.0 / self.MAX_REQUESTS_PER_SECOND
        self._last_request = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request = time.monotonic()

    def get(self, url: str) -> requests.Response:
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise
                wait = 2**attempt
                log.warning("Network error on %s (%s), retrying in %ss", url, exc, wait)
                time.sleep(wait)
                continue

            if resp.ok:
                return resp

            if resp.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                wait = 2**attempt
                log.warning("HTTP %s on %s, retrying in %ss", resp.status_code, url, wait)
                time.sleep(wait)
                continue

            resp.raise_for_status()

        raise RuntimeError(f"Failed to fetch {url}")

    def get_json(self, url: str) -> Any:
        return self.get(url).json()

    def get_bytes(self, url: str) -> bytes:
        return self.get(url).content