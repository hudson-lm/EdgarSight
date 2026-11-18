import math

from finrag.dashboard import formatting


def test_billions():
    assert formatting.billions(416_161_000_000) == "$416.2B"


def test_percent():
    assert formatting.percent(0.4234) == "42.3%"


def test_missing_values_show_na():
    assert formatting.billions(None) == "n/a"
    assert formatting.percent(math.nan) == "n/a"


def test_yoy_delta():
    assert formatting.yoy_delta(0.057) == "+5.7% YoY"
    assert formatting.yoy_delta(-0.02) == "-2.0% YoY"
    assert formatting.yoy_delta(math.nan) is None