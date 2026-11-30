from finrag.search.fusion import reciprocal_rank_fusion


def test_item_in_both_lists_wins():
    vector = [10, 20, 30]
    keyword = [30, 40]
    merged = reciprocal_rank_fusion([vector, keyword], k=60)
    ids = []
    for chunk_id, _score in merged:
        ids.append(chunk_id)
    # 30 is 3rd in one list and 1st in the other: it beats 10, which is only in one list.
    assert ids[0] == 30
    assert set(ids) == {10, 20, 30, 40}


def test_score_formula():
    merged = dict(reciprocal_rank_fusion([[7]], k=60))
    assert merged[7] == 1 / 61


def test_empty_lists():
    assert reciprocal_rank_fusion([[], []]) == []