import numpy as np
import pandas as pd
import pytest

from finrag.prices.check_times import hour_counts, timezone_verdict
from finrag.prices.download import normalize


def yahoo_frame(ticker="SPY"):
    """The shape yfinance 1.x returns: two header levels, (Price, Ticker)."""
    index = pd.DatetimeIndex(["2025-01-02", "2025-01-03", "2025-01-06"], name="Date")
    columns = pd.MultiIndex.from_product(
        [["Adj Close", "Close", "High", "Low", "Open", "Volume"], [ticker]],
        names=["Price", "Ticker"],
    )
    data = [
        [580.0, 584.6, 590.0, 580.5, 589.4, 50_000_000],
        [np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],     # a day Yahoo has no price for
        [588.0, 592.7, 595.0, 586.0, 590.0, 45_000_000],
    ]
    return pd.DataFrame(data, index=index, columns=columns)


def test_normalize_flattens_headers_and_drops_empty_days():
    df = normalize(yahoo_frame())
    assert list(df.columns) == ["trade_date", "open", "high", "low", "close", "adj_close", "volume"]
    assert len(df) == 2
    assert str(df["trade_date"][0]) == "2025-01-02"
    assert df["adj_close"][1] == 588.0
    assert df["volume"].dtype == "int64"


def test_normalize_needs_adjusted_close():
    raw = yahoo_frame().drop(columns="Adj Close", level=0)
    with pytest.raises(ValueError, match="auto_adjust"):
        normalize(raw)


def test_normalize_empty():
    assert normalize(pd.DataFrame()).empty


def test_hour_counts():
    assert hour_counts([16, 6, 16]) == {6: 1, 16: 2}


def test_timezone_verdict():
    assert timezone_verdict([6, 7, 16, 16, 17]) == "eastern"    # 6-9 is possible only in New York time
    assert timezone_verdict([1, 2, 20, 21]) == "utc"            # 0-3 is possible only in real UTC
    assert timezone_verdict([12, 16]) == "unclear"