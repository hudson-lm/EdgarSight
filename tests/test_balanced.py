from finrag.search.balanced import balanced_search, take_turns
from finrag.search.filters import SearchFilters
from tests.helpers import make_result


def test_take_turns_mixes_lists_in_order():
    assert take_turns([[1, 2], [10, 20, 30]]) == [1, 10, 2, 20, 30]


def fake_search_by_ticker(results_by_ticker, calls):
    def search_fn(conn, embedder, query, filters, limit):
        calls.append(filters.tickers)
        return results_by_ticker[filters.tickers[0]]
    return search_fn


def test_each_company_is_searched_and_results_alternate():
    apple = [make_result(1, "a1", ticker="AAPL"), make_result(2, "a2", ticker="AAPL")]
    microsoft = [make_result(3, "m1", ticker="MSFT"), make_result(4, "m2", ticker="MSFT")]
    calls = []
    search_fn = fake_search_by_ticker({"AAPL": apple, "MSFT": microsoft}, calls)

    filters = SearchFilters(tickers=["AAPL", "MSFT"], forms=["10-K"])
    results = balanced_search(None, None, "gross margin", filters, limit=3, search_fn=search_fn)

    assert calls == [["AAPL"], ["MSFT"]]            # one search per company
    tickers = []
    for result in results:
        tickers.append(result.ticker)
    assert tickers == ["AAPL", "MSFT", "AAPL"]      # taking turns, cut to the limit


def test_one_company_is_a_normal_search():
    calls = []
    search_fn = fake_search_by_ticker({"AAPL": [make_result(1, "a1", ticker="AAPL")]}, calls)
    balanced_search(None, None, "risks", SearchFilters(tickers=["AAPL"]), limit=5, search_fn=search_fn)
    assert calls == [["AAPL"]]