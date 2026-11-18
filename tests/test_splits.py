import datetime as dt

from finrag.xbrl.loader import read_splits


def test_read_splits(tmp_path):
    path = tmp_path / "splits.yaml"
    path.write_text(
        "aapl:\n"
        "  - {date: 2014-06-09, ratio: 7}\n"
        "  - {date: 2020-08-31, ratio: 4}\n",
        encoding="utf-8",
    )
    assert read_splits(path) == [
        ("AAPL", dt.date(2014, 6, 9), 7.0),
        ("AAPL", dt.date(2020, 8, 31), 4.0),
    ]


def test_empty_file_gives_no_splits(tmp_path):
    path = tmp_path / "splits.yaml"
    path.write_text("# nothing yet\n", encoding="utf-8")
    assert read_splits(path) == []