from datetime import date

from finrag.answer.dedupe import remove_near_duplicates, similarity
from tests.helpers import make_result

RISK = "Because China-based suppliers provide significant portions of our components, trade disputes could harm us."


def test_similarity_ignores_numbers():
    assert similarity("Revenue grew 12% in 2024", "Revenue grew 15% in 2025") == 1.0
    assert similarity("supply chain risk", "share repurchases") == 0.0


def test_keeps_newest_copy_in_place_of_the_first():
    results = [
        make_result(1, RISK, filed=date(2025, 5, 2)),
        make_result(2, "Our cloud business faces intense competition."),
        make_result(3, "Table of Contents " + RISK, filed=date(2026, 2, 6)),
    ]
    kept = remove_near_duplicates(results)
    assert [r.chunk_id for r in kept] == [3, 2]   # 3 replaced 1, and kept its position


def test_different_texts_are_all_kept():
    results = [make_result(1, "apples"), make_result(2, "oranges")]
    assert len(remove_near_duplicates(results)) == 2