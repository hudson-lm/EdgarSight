from finrag.answer.citations import check_citations


def test_valid_and_invalid_citations():
    answer = "Supply is concentrated in Asia [2]. Tariffs could raise costs [1][2]. See also [9]."
    check = check_citations(answer, n_sources=3)
    assert check.cited == [2, 1]      # order of first use, no repeats
    assert check.invalid == [9]


def test_no_citations():
    check = check_citations("No brackets here.", n_sources=3)
    assert check.cited == []
    assert check.invalid == []