from __future__ import annotations
"""Turn the nested companyfacts.json into flat rows ready for the database."""
"""will parse the value to the database"""


from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

TAXONOMIES = ("us-gaap", "dei")


@dataclass(frozen=True)
class FactRow:
    cik: int
    taxonomy: str
    tag: str
    unit: str
    period_start: str | None
    period_end: str
    value: float | int
    accession_number: str
    fiscal_year: int | None
    fiscal_period: str | None
    form: str | None
    filed_date: str
    frame: str | None

    def as_tuple(self) -> tuple:
        return (
            self.cik, self.taxonomy, self.tag, self.unit, self.period_start,
            self.period_end, self.value, self.accession_number, self.fiscal_year,
            self.fiscal_period, self.form, self.filed_date, self.frame,
        )


def iter_facts(companyfacts: dict[str, Any]) -> Iterator[FactRow]:
    """Walk facts -> taxonomy -> tag -> units -> unit -> [values] and yield one row per value."""
    cik = int(companyfacts["cik"])
    facts = companyfacts.get("facts", {})

    for taxonomy in TAXONOMIES:
        for tag, tag_data in facts.get(taxonomy, {}).items():
            for unit, values in tag_data.get("units", {}).items():
                for v in values:
                    yield FactRow(
                        cik=cik,
                        taxonomy=taxonomy,
                        tag=tag,
                        unit=unit,
                        period_start=v.get("start"),  # missing for balance sheet items
                        period_end=v["end"],
                        value=v["val"],
                        accession_number=v["accn"],
                        fiscal_year=v.get("fy"),
                        fiscal_period=v.get("fp"),
                        form=v.get("form"),
                        filed_date=v["filed"],
                        frame=v.get("frame"),
                    )