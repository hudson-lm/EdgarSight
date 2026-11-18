"""Find the Item sections (Item 1A, Item 7, ...) in the clean text of a filing."""
from __future__ import annotations

import re
from dataclasses import dataclass

# Official item names. Using a fixed catalogue (instead of whatever title the company printed) gives clean, comparable names across companies.
ITEMS_10K = {
    ("I", "1"): "Business",
    ("I", "1A"): "Risk Factors",
    ("I", "1B"): "Unresolved Staff Comments",
    ("I", "1C"): "Cybersecurity",
    ("I", "2"): "Properties",
    ("I", "3"): "Legal Proceedings",
    ("I", "4"): "Mine Safety Disclosures",
    ("II", "5"): "Market for Registrant's Common Equity",
    ("II", "6"): "[Reserved]",
    ("II", "7"): "Management's Discussion and Analysis",
    ("II", "7A"): "Quantitative and Qualitative Disclosures About Market Risk",
    ("II", "8"): "Financial Statements and Supplementary Data",
    ("II", "9"): "Changes in and Disagreements with Accountants",
    ("II", "9A"): "Controls and Procedures",
    ("II", "9B"): "Other Information",
    ("II", "9C"): "Disclosure Regarding Foreign Jurisdictions that Prevent Inspections",
    ("III", "10"): "Directors, Executive Officers and Corporate Governance",
    ("III", "11"): "Executive Compensation",
    ("III", "12"): "Security Ownership of Certain Beneficial Owners and Management",
    ("III", "13"): "Certain Relationships and Related Transactions",
    ("III", "14"): "Principal Accountant Fees and Services",
    ("IV", "15"): "Exhibits and Financial Statement Schedules",
    ("IV", "16"): "Form 10-K Summary",
}

ITEMS_10Q = {
    ("I", "1"): "Financial Statements",
    ("I", "2"): "Management's Discussion and Analysis",
    ("I", "3"): "Quantitative and Qualitative Disclosures About Market Risk",
    ("I", "4"): "Controls and Procedures",
    ("II", "1"): "Legal Proceedings",
    ("II", "1A"): "Risk Factors",
    ("II", "2"): "Unregistered Sales of Equity Securities and Use of Proceeds",
    ("II", "3"): "Defaults Upon Senior Securities",
    ("II", "4"): "Mine Safety Disclosures",
    ("II", "5"): "Other Information",
    ("II", "6"): "Exhibits",
}

# In a 10-K the item number alone tells you the part. Used when the "PART II" heading cannot be found.
PART_OF_10K_ITEM = {item: part for (part, item) in ITEMS_10K}

# Sections we expect in every filing. Used for the quality report.
KEY_ITEMS = {
    "10-K": [("I", "1"), ("I", "1A"), ("II", "7"), ("II", "7A"), ("II", "8")],
    "10-Q": [("I", "1"), ("I", "2"), ("II", "1A")],
}

# "Item 1A.", "ITEM 7 -", "Item 12 ." at the start of a line.
# \u2013 and \u2014 are the en dash and em dash some filings use after the number.
ITEM_LINE = re.compile(r"^item\s+(\d{1,2}[a-c]?)\s*(?=[.:\-\u2013\u2014|\s]|$)", re.IGNORECASE)
# "PART I", "Part II -" at the start of a line.
PART_LINE = re.compile(r"^part\s+(iv|i{1,3})\b", re.IGNORECASE)
SIGNATURES_LINE = re.compile(r"^signatures?$", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class Section:
    part: str
    item: str
    title: str
    start: int  # character position in the clean text (for citations)
    end: int
    text: str


@dataclass(frozen=True)
class _Candidate:
    part: str
    item: str
    start: int


def _catalogue(form: str) -> dict[tuple[str, str], str]:
    return ITEMS_10K if form.startswith("10-K") else ITEMS_10Q


def _find_candidates(text: str, form: str) -> list[_Candidate]:
    """Every line that looks like an Item heading, with the Part it belongs to."""
    catalogue = _catalogue(form)
    is_10k = form.startswith("10-K")
    candidates: list[_Candidate] = []
    current_part: str | None = None
    pos = 0

    for line in text.split("\n"):
        part_match = PART_LINE.match(line)
        if part_match:
            current_part = part_match.group(1).upper()

        item_match = ITEM_LINE.match(line)
        # A bare "Item 1A" with nothing after it is a running page header
        # (repeated at the top of every page), not a heading. Real headings
        # have a title or at least a full stop: "Item 1A. Risk Factors".
        if item_match and line[item_match.end():].strip():
            item = item_match.group(1).upper()
            part = PART_OF_10K_ITEM.get(item) if is_10k else current_part
            if part is not None and (part, item) in catalogue:
                candidates.append(_Candidate(part, item, pos))

        pos += len(line) + 1  # +1 for the "\n" removed by split
    return candidates


def find_sections(text: str, form: str) -> list[Section]:
    """Split the clean text of a 10-K or 10-Q into its Item sections.

    Each heading appears at least twice: once in the table of contents and once
    where the section really starts. Two rules pick the real one:

    1. Sections come in a fixed order (Item 1, 1A, 1B, ...), so each item must
       start after the previous one. This skips the table of contents once the
       first real section is found.
    2. Among the remaining candidates, keep the one with the most text after
       it. A table-of-contents line is followed almost immediately by the next
       entry; a real heading is followed by the whole section.
    """
    candidates = _find_candidates(text, form)
    if not candidates:
        return []

    # Length of text after each candidate, up to the next candidate.
    spans = [
        (candidates[i + 1].start if i + 1 < len(candidates) else len(text)) - c.start
        for i, c in enumerate(candidates)
    ]

    catalogue = _catalogue(form)
    chosen: list[_Candidate] = []
    cursor = -1
    for key in catalogue:  # dicts keep insertion order: Item 1, 1A, 1B, ...
        options = [
            (span, c) for span, c in zip(spans, candidates)
            if (c.part, c.item) == key and c.start > cursor
        ]
        if not options:
            continue  # this filing does not have this item
        _, best = max(options, key=lambda pair: pair[0])
        chosen.append(best)
        cursor = best.start

    if not chosen:
        return []

    # The last section ends at the signatures, not at the end of the document.
    doc_end = len(text)
    for match in SIGNATURES_LINE.finditer(text):
        if match.start() > chosen[-1].start:
            doc_end = match.start()
            break

    sections = []
    for i, cand in enumerate(chosen):
        end = chosen[i + 1].start if i + 1 < len(chosen) else doc_end
        sections.append(
            Section(
                part=cand.part,
                item=cand.item,
                title=catalogue[(cand.part, cand.item)],
                start=cand.start,
                end=end,
                text=text[cand.start:end].strip(),
            )
        )
    return sections


def missing_key_items(sections: list[Section], form: str) -> list[str]:
    found = {(s.part, s.item) for s in sections}
    expected = KEY_ITEMS["10-K" if form.startswith("10-K") else "10-Q"]
    return [f"Part {p} Item {i}" for p, i in expected if (p, i) not in found]