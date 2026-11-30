import math

import numpy as np

from finrag.chunking.chunker import Chunk
from finrag.chunking.loader import SectionRow, embedding_input
from finrag.embeddings import _normalise, to_pgvector


def test_normalise_gives_length_one():
    vector = _normalise(np.array([3.0, 4.0]))
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0)


def test_to_pgvector_format():
    assert to_pgvector([0.5, -0.25]) == "[0.500000,-0.250000]"


def test_embedding_input_has_context_header():
    section = SectionRow(
        id=1, ticker="AAPL", form="10-K", filing_date="2025-10-31",
        part="I", item="1A", title="Risk Factors", char_start=0, text="...",
    )
    chunk = Chunk(index=0, start=0, end=20, text="Supply chains can break.")
    text = embedding_input(section, chunk)
    assert text.startswith("AAPL 10-K filed 2025-10-31. Part I, Item 1A: Risk Factors.")
    assert text.endswith("Supply chains can break.")