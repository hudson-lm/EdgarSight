"""Chunk every section, embed the chunks, and store them in Postgres.

To run:  python -m finrag.chunking.loader
"""
from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass

import psycopg

from finrag.chunking.chunker import Chunk, chunk_section
from finrag.config import get_settings, load_watchlist
from finrag.db.connection import connect
from finrag.embeddings import Embedder, to_pgvector

log = logging.getLogger(__name__)

# Sections that are only lists of exhibits: nothing useful to search.
SKIP_SECTIONS = {
    ("10-K", "IV", "15"),
    ("10-K", "IV", "16"),
    ("10-Q", "II", "6"),
}


@dataclass(frozen=True)
class SectionRow:
    id: int
    ticker: str
    form: str
    filing_date: str
    part: str
    item: str
    title: str
    char_start: int
    text: str


def sections_to_chunk(conn: psycopg.Connection, tickers: list[str]) -> list[SectionRow]:
    """Sections that have no chunks yet, so a rerun only does the new work."""
    rows = conn.execute(
        """
        SELECT s.id, c.ticker, f.form, f.filing_date::text,
               s.part, s.item, s.title, s.char_start, s.text
        FROM filing_sections s
        JOIN filings f ON f.accession_number = s.accession_number
        JOIN companies c ON c.cik = f.cik
        WHERE c.ticker = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM chunks ch WHERE ch.section_id = s.id)
        ORDER BY c.ticker, f.filing_date, s.char_start
        """,
        (tickers,),
    ).fetchall()

    sections = []
    for row in rows:
        section = SectionRow(*row)
        if (section.form, section.part, section.item) in SKIP_SECTIONS:
            continue
        sections.append(section)
    return sections


def embedding_input(section: SectionRow, chunk: Chunk) -> str:
    """The text given to the model: a short header with context, then the chunk.

    For instance, A chunk such as "Revenue grew 6% compared to last year" means little on its
    own. The HEADER tells the model which company, filing and section it comes
    from, which makes search results more accurate. Only the chunk itself is
    stored and shown to the user.
    """
    header = (
        f"{section.ticker} {section.form} filed {section.filing_date}. "
        f"Part {section.part}, Item {section.item}: {section.title}."
    )
    return header + "\n" + chunk.text


def save_chunks(
    conn: psycopg.Connection,
    section_id: int,
    chunks: list[Chunk],
    vectors: list[list[float]],
) -> None:
    rows = []
    for chunk, vector in zip(chunks, vectors):
        rows.append(
            (section_id, chunk.index, chunk.start, chunk.end, chunk.text, to_pgvector(vector))
        )

    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO chunks (section_id, chunk_index, char_start, char_end, text, embedding)
            VALUES (%s, %s, %s, %s, %s, %s::vector)
            """,
            rows,
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Chunk and embed filing sections")
    parser.add_argument("--tickers", nargs="+", help="Override the watchlist tickers")
    parser.add_argument("--limit", type=int, help="Only process this many sections (for a quick test)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    settings = get_settings()
    if args.tickers:
        tickers = [t.upper() for t in args.tickers]
    else:
        tickers = load_watchlist().tickers

    with connect(autocommit=True) as conn:
        sections = sections_to_chunk(conn, tickers)
        if args.limit:
            sections = sections[: args.limit]
        log.info("%d sections to chunk and embed", len(sections))
        if not sections:
            return

        log.info("Loading embedding model (the first run downloads it)...")
        embedder = Embedder(cache_dir=settings.data_dir / "models")

        started = time.monotonic()
        total_chunks = 0
        for number, section in enumerate(sections, start=1):
            chunks = chunk_section(section.text, section.char_start)
            if not chunks:
                continue

            inputs = []
            for chunk in chunks:
                inputs.append(embedding_input(section, chunk))

            vectors = embedder.embed_documents(inputs)
            save_chunks(conn, section.id, chunks, vectors)
            total_chunks += len(chunks)

            if number % 50 == 0 or number == len(sections):
                elapsed = time.monotonic() - started
                log.info(
                    "%d/%d sections, %d chunks, %.1f chunks per second",
                    number, len(sections), total_chunks, total_chunks / elapsed,
                )

    log.info("Done: %d chunks stored", total_chunks)


if __name__ == "__main__":
    main()