from datetime import date

from finrag.search.filters import SearchFilters, build_where


def test_no_filters_matches_everything():
    assert build_where(SearchFilters()) == ("TRUE", [])


def test_filters_become_parameters():
    where, params = build_where(
        SearchFilters(tickers=["aapl"], forms=["10-K"], filed_from=date(2024, 1, 1))
    )
    assert where == "c.ticker = ANY(%s) AND f.form = ANY(%s) AND f.filing_date >= %s"
    assert params == [["AAPL"], ["10-K"], date(2024, 1, 1)]


def test_values_never_appear_in_sql():
    # A hostile value stays a parameter, it is never pasted into the SQL text.
    where, params = build_where(SearchFilters(tickers=["X'; DROP TABLE chunks; --"]))
    assert "DROP" not in where
    assert params == [["X'; DROP TABLE CHUNKS; --"]]

def test_accessions_limit_the_search_to_those_filings():
    where, params = build_where(SearchFilters(accessions=["0001-25-000001", "0001-25-000002"]))
    assert where == "f.accession_number = ANY(%s)"
    assert params == [["0001-25-000001", "0001-25-000002"]]