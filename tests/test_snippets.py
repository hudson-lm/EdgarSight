from finrag.search.snippets import snippet

TEXT = (
    "iPad is the Company's line of tablets. " * 10
    + "The Company's spatial computer is Apple Vision Pro. "
    + "Wearables include Apple Watch. " * 10
)


def test_centres_on_exact_phrase():
    piece = snippet(TEXT, "Vision Pro", width=120)
    assert "Apple Vision Pro" in piece
    assert piece.startswith("…")      # cut from the middle of the chunk


def test_falls_back_to_longest_word():
    piece = snippet(TEXT, "what does spatial mean", width=120)
    assert "spatial" in piece


def test_no_match_shows_start():
    piece = snippet(TEXT, "zzz qqq", width=50)
    assert piece.startswith("iPad is")
    assert piece.endswith("…")