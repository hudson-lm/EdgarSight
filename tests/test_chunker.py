from finrag.chunking.chunker import chunk_section

PARAGRAPH = "Supply chains can break when one supplier fails. " * 10   # about 500 characters


def make_section(n_paragraphs: int) -> str:
    lines = ["Item 1A. Risk Factors"]
    for i in range(n_paragraphs):
        lines.append(f"Risk {i}")              # a short heading line
        lines.append(PARAGRAPH.strip())
    return "\n".join(lines)


def test_chunks_point_into_the_document():
    section = make_section(8)
    document = "COVER PAGE\n" + section + "\nSIGNATURES"
    section_start = len("COVER PAGE\n")

    for chunk in chunk_section(section, section_start):
        assert document[chunk.start:chunk.end] == chunk.text


def test_chunk_sizes_stay_within_limits():
    chunks = chunk_section(make_section(20), 0, target_chars=1200, max_chars=1800)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk.text) <= 1800


def test_short_heading_is_repeated_in_next_chunk():
    # The overlap carries a short last line (often a heading) into the next chunk.
    chunks = chunk_section(make_section(20), 0, target_chars=1200, overlap_chars=200)
    overlapping = 0
    for previous, current in zip(chunks, chunks[1:]):
        if current.start < previous.end:
            overlapping += 1
    assert overlapping > 0


def test_very_long_line_is_split_at_sentences():
    long_line = "This is one sentence about risk. " * 200   # about 6,600 characters
    chunks = chunk_section(long_line.strip(), 0, target_chars=1200, max_chars=1800)
    assert len(chunks) >= 4
    for chunk in chunks:
        assert len(chunk.text) <= 1800
        assert chunk.text.endswith(".")              # cut at a sentence end


def test_empty_section_gives_no_chunks():
    assert chunk_section("", 0) == []