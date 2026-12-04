from collections import Counter
from datetime import date

import pytest

from finrag.changes.pairs import SectionText, find_previous
from finrag.changes.text_diff import (
    cosine_similarity, sentence_diff, split_sentences, word_counts,
)

OLD = (
    "We depend on a small number of suppliers for key components. "
    "Revenue was $60.9 billion in fiscal year 2024 and grew strongly. "
    "Our business could be harmed by changes in tax laws in many countries."
)
NEW = (
    "We depend on a small number of suppliers for key components. "
    "Revenue was $130.5 billion in fiscal year 2025 and grew strongly. "
    "New export controls could prevent us from selling our products in China."
)


def test_word_counts_ignore_case_and_numbers():
    assert word_counts("Revenue rose 12% and REVENUE fell") == Counter(
        {"revenue": 2, "rose": 1, "and": 1, "fell": 1}
    )


def test_cosine_similarity():
    a = word_counts("supply chain risk")
    assert cosine_similarity(a, a) == pytest.approx(1.0)
    assert cosine_similarity(a, word_counts("supply chain risk supply chain risk")) == pytest.approx(1.0)
    assert cosine_similarity(a, word_counts("tariffs and taxes")) == 0.0
    assert cosine_similarity(a, Counter()) is None


def test_split_sentences_skips_short_fragments():
    sentences = split_sentences("Item 1A. Risk Factors. " + OLD)
    assert len(sentences) == 3
    assert sentences[0].startswith("We depend")


def test_sentence_diff_ignores_changed_figures():
    diff = sentence_diff(OLD, NEW)
    assert diff.n_sentences == 3
    assert diff.added == ["New export controls could prevent us from selling our products in China."]
    assert diff.removed == ["Our business could be harmed by changes in tax laws in many countries."]


def section(accession, form, report_date, title="Risk Factors"):
    return SectionText(accession, "NVDA", form, report_date, title, "text")


def test_pairs_are_year_over_year_and_same_form_and_section():
    sections = [
        section("q1-2024", "10-Q", date(2024, 4, 28)),
        section("q2-2024", "10-Q", date(2024, 7, 28)),
        section("q1-2025", "10-Q", date(2025, 4, 27)),
        section("k-2024", "10-K", date(2024, 1, 28)),
        section("k-2025", "10-K", date(2025, 1, 26)),
        section("k-2025-mda", "10-K", date(2025, 1, 26), title="Management's Discussion and Analysis"),
    ]
    pairs = set()
    for older, newer in find_previous(sections):
        pairs.add((older.accession_number, newer.accession_number))
    assert pairs == {("q1-2024", "q1-2025"), ("k-2024", "k-2025")}   # Q1 with Q1, never Q2 with Q1


def test_short_pointer_sections_are_skipped():
    from finrag.changes.loader import compare

    full = " ".join(f"Risk number {i} could adversely affect our business and results." for i in range(12))
    pointer = "There have been no material changes to the risk factors in our Annual Report on Form 10-K."
    older = SectionText("a", "TSLA", "10-Q", date(2022, 9, 30), "Risk Factors", full)
    newer = SectionText("b", "TSLA", "10-Q", date(2023, 9, 30), "Risk Factors", pointer)
    assert compare(older, newer) is None
    assert compare(older, older) is not None


def test_lightly_edited_sentence_is_not_new():
    old = "Our products may be subject to export controls that limit sales to customers in China and other regions."
    new = "Our products may be subject to new export controls that limit sales to customers in China and other countries."
    diff = sentence_diff(old, new)
    assert diff.added == []
    assert diff.removed == []


def test_page_headers_and_bullets_are_cleaned():
    text = (
        "These laws are evolving and involve matters central to our business, including: "
        "\u2022Privacy laws such as the GDPR and the CCPA, which apply in many places. "
        "Table of Contents | Alphabet Inc. \u2022Data protection laws passed by many states within the U.S."
    )
    sentences = split_sentences(text)
    assert len(sentences) == 3
    assert sentences[2] == "Data protection laws passed by many states within the U.S."
    for sentence in sentences:
        assert "Table of Contents" not in sentence