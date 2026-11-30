from __future__ import annotations

import re
from dataclasses import dataclass

# Sizes in characters. About 4 characters make one token, so 1,200 characters is roughly 300 tokens, which is comfortably inside the embedding model's 512-token limit.
TARGET_CHARS = 1200
MAX_CHARS = 1800
OVERLAP_CHARS = 200

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int 
    start: int   # character position in the filing's clean text (for citations)
    end: int
    text: str


@dataclass(frozen=True)
class _Piece:
    start: int   # position inside the section text
    end: int


def _split_long_line(line_start: int, line: str, max_chars: int) -> list[_Piece]:
    """Split one very long line into sentences, and sentences into hard cuts if needed."""
    pieces = []
    sentence_start = 0
    # Where each sentence ends, plus the end of the line itself.
    boundaries = []
    for match in SENTENCE_END.finditer(line):
        boundaries.append(match.start())
    boundaries.append(len(line))

    for boundary in boundaries:
        sentence_end = boundary
        # A single "sentence" can still be huge (e.g. a long list). Cut it hard.
        while sentence_end - sentence_start > max_chars:
            pieces.append(_Piece(line_start + sentence_start, line_start + sentence_start + max_chars))
            sentence_start += max_chars
        if sentence_end > sentence_start:
            pieces.append(_Piece(line_start + sentence_start, line_start + sentence_end))
        sentence_start = boundary
        # Skip the whitespace between sentences.
        while sentence_start < len(line) and line[sentence_start].isspace():
            sentence_start += 1

    return pieces


def _split_into_pieces(text: str, max_chars: int) -> list[_Piece]:
    """One piece per line (paragraph or table row), splitting lines that are too long."""
    pieces = []
    pos = 0
    for line in text.split("\n"):
        if line:
            if len(line) <= max_chars:
                pieces.append(_Piece(pos, pos + len(line)))
            else:
                pieces.extend(_split_long_line(pos, line, max_chars))
        pos += len(line) + 1  # +1 for the "\n" removed by split
    return pieces


def chunk_section(
    section_text: str,
    section_start: int,
    target_chars: int = TARGET_CHARS,
    max_chars: int = MAX_CHARS,
    overlap_chars: int = OVERLAP_CHARS,
) -> list[Chunk]:
    """Group whole lines into chunks of about target_chars."""
    pieces = _split_into_pieces(section_text, max_chars)
    groups: list[list[_Piece]] = []
    current: list[_Piece] = []

    for piece in pieces:
        if current:
            current_length = piece.end - current[0].start
            if current_length > target_chars:
                groups.append(current)
                current = _overlap_tail(current, piece, overlap_chars, max_chars)
        current.append(piece)

    if current:
        groups.append(current)

    chunks = []
    for index, group in enumerate(groups):
        start = group[0].start
        end = group[-1].end
        chunks.append(
            Chunk(
                index=index,
                start=section_start + start,
                end=section_start + end,
                text=section_text[start:end],
            )
        )
    return chunks


def _overlap_tail(
    previous: list[_Piece], next_piece: _Piece, overlap_chars: int, max_chars: int
) -> list[_Piece]:
    """The last few pieces of the previous chunk, to repeat at the start of the next one."""
    tail: list[_Piece] = []
    for piece in reversed(previous):
        tail_length = previous[-1].end - piece.start
        if tail_length > overlap_chars:
            break
        tail.insert(0, piece)

    # Don't let the overlap push the new chunk over the maximum size.
    if tail and next_piece.end - tail[0].start > max_chars:
        return []
    return tail