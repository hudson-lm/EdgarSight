from datetime import date, datetime

from finrag.events.timing import event_day, session

# Mon 27 Oct to Mon 3 Nov 2025, then Wed 26 and Fri 28 Nov (Thanksgiving, the 27th, is a holiday)
DAYS = [
    date(2025, 10, 27), date(2025, 10, 28), date(2025, 10, 29), date(2025, 10, 30),
    date(2025, 10, 31), date(2025, 11, 3), date(2025, 11, 26), date(2025, 11, 28),
]


def test_after_close_reacts_next_trading_day():
    assert event_day(datetime(2025, 10, 28, 16, 7), DAYS) == date(2025, 10, 29)
    assert event_day(datetime(2025, 10, 28, 16, 0), DAYS) == date(2025, 10, 29)   # 4pm exactly is after the close


def test_before_open_and_during_trading_react_same_day():
    assert event_day(datetime(2025, 10, 31, 6, 1), DAYS) == date(2025, 10, 31)
    assert event_day(datetime(2025, 10, 30, 15, 7), DAYS) == date(2025, 10, 30)


def test_weekend_holiday_and_friday_evening_move_to_next_trading_day():
    assert event_day(datetime(2025, 11, 1, 10, 0), DAYS) == date(2025, 11, 3)     # Saturday
    assert event_day(datetime(2025, 10, 31, 20, 0), DAYS) == date(2025, 11, 3)    # Friday evening
    assert event_day(datetime(2025, 11, 27, 8, 0), DAYS) == date(2025, 11, 28)    # Thanksgiving


def test_no_day0_after_the_last_price():
    assert event_day(datetime(2025, 11, 28, 17, 0), DAYS) is None


def test_session_labels():
    trading = set(DAYS)
    assert session(datetime(2025, 10, 31, 6, 1), trading) == "before open"
    assert session(datetime(2025, 10, 30, 15, 7), trading) == "market hours"
    assert session(datetime(2025, 10, 28, 16, 7), trading) == "after close"
    assert session(datetime(2025, 11, 1, 10, 0), trading) == "non-trading day"