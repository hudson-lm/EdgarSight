"""Small builders shared by several tests."""
from datetime import date

from finrag.search.retrieval import SearchResult


def make_result(chunk_id: int, text: str, filed: date = date(2025, 10, 31), ticker: str = "AAPL") -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id, score=0.03, vector_rank=1, keyword_rank=None,
        ticker=ticker, form="10-K", filing_date=filed, part="I", item="1A",
        title="Risk Factors", accession_number=f"acc-{chunk_id}", url=f"https://sec.gov/{chunk_id}",
        char_start=0, char_end=len(text), text=text,
    )