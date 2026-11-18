from finrag.xbrl.parser import iter_facts

FAKE_COMPANYFACTS = {
    "cik": 320193,
    "entityName": "Apple Inc.",
    "facts": {
        "us-gaap": {
            "NetIncomeLoss": {
                "label": "Net Income (Loss)",
                "units": {
                    "USD": [
                        {
                            "start": "2024-09-29", "end": "2025-09-27", "val": 112010000000,
                            "accn": "0000320193-25-000079", "fy": 2025, "fp": "FY",
                            "form": "10-K", "filed": "2025-10-31", "frame": "CY2025",
                        }
                    ]
                },
            },
            "Assets": {
                "label": "Assets",
                "units": {
                    "USD": [
                        {
                            "end": "2025-09-27", "val": 359241000000,
                            "accn": "0000320193-25-000079", "fy": 2025, "fp": "FY",
                            "form": "10-K", "filed": "2025-10-31",
                        }
                    ]
                },
            },
        },
        "ifrs-full": {
            "Revenue": {"units": {"USD": [{"end": "2025-09-27", "val": 1, "accn": "x", "filed": "2025-10-31"}]}}
        },
    },
}


def test_flattens_all_values():
    rows = list(iter_facts(FAKE_COMPANYFACTS))
    assert {r.tag for r in rows} == {"NetIncomeLoss", "Assets"}


def test_duration_fact_has_start_date():
    row = next(r for r in iter_facts(FAKE_COMPANYFACTS) if r.tag == "NetIncomeLoss")
    assert row.period_start == "2024-09-29"
    assert row.value == 112010000000
    assert row.cik == 320193


def test_balance_sheet_fact_has_no_start_date():
    row = next(r for r in iter_facts(FAKE_COMPANYFACTS) if r.tag == "Assets")
    assert row.period_start is None
    assert row.frame is None


def test_ignores_other_taxonomies():
    assert all(r.taxonomy == "us-gaap" for r in iter_facts(FAKE_COMPANYFACTS))