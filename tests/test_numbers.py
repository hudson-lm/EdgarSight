from finrag.answer.numbers import unverified_numbers

EVIDENCE = ["NVDA revenue, FY2025: $130.50 billion. FY2024: $60.92 billion. Change: +114.2%."]


def test_numbers_from_evidence_pass_even_when_rounded():
    answer = "Revenue rose 114% to $130.5 billion in FY2025 [F1]."
    assert unverified_numbers(answer, EVIDENCE) == []


def test_invented_number_is_flagged():
    answer = "Revenue rose 126% to $130.5 billion [F1]."
    assert unverified_numbers(answer, EVIDENCE) == ["126"]


def test_years_citations_and_small_counts_are_ignored():
    answer = "In 2025 [1][F1], over 3 years, revenue was $60.92 billion."
    assert unverified_numbers(answer, EVIDENCE) == []


def test_dollar_percent_typo_is_fixed():
    from finrag.answer.numbers import fix_dollar_percent

    assert fix_dollar_percent("grew by $114.2% to $130.5 billion") == "grew by 114.2% to $130.5 billion"

def test_millions_written_as_billions_pass():
    evidence = ["Total gross margin | 195,201 | 180,683"]
    answer = "Gross margin was $195.2 billion, up from $180.7 billion [3]."
    assert unverified_numbers(answer, evidence) == []