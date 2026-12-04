"""Read sections from Postgres, score the changes, store them in section_changes."""
from __future__ import annotations

from dataclasses import dataclass

import psycopg

from finrag.changes.pairs import SectionText, find_previous
from finrag.changes.text_diff import cosine_similarity, sentence_diff, split_sentences, word_counts

SECTIONS = ["Risk Factors", "Management's Discussion and Analysis"]
MAX_STORED_SENTENCES = 30   # per filing and direction, the longest ones
MIN_SENTENCES = 10


@dataclass(frozen=True)
class Change:
    accession_number: str
    previous_accession: str
    title: str
    similarity: float
    n_sentences: int
    added: list[str]
    removed: list[str]


def load_sections(conn: psycopg.Connection, titles: list[str]) -> list[SectionText]:
    rows = conn.execute(
        """
        SELECT fs.accession_number, c.ticker, f.form, f.report_date, fs.title, fs.text
        FROM filing_sections fs
        JOIN filings f ON f.accession_number = fs.accession_number
        JOIN companies c ON c.cik = f.cik
        WHERE fs.title = ANY(%s)
          AND f.form IN ('10-K', '10-Q')
          AND f.report_date IS NOT NULL
        """,
        (titles,),
    ).fetchall()
    sections = []
    for row in rows:
        sections.append(SectionText(*row))
    return sections


def longest(sentences: list[str], limit: int) -> list[str]:
    """Keep the longest sentences: short ones are usually headings or fragments."""
    return sorted(sentences, key=len, reverse=True)[:limit]


def compare(older: SectionText, newer: SectionText) -> Change | None:
    """None when the pair can't be compared: empty text, or a short pointer section."""
    if len(split_sentences(older.text)) < MIN_SENTENCES:
        return None
    if len(split_sentences(newer.text)) < MIN_SENTENCES:
        return None
    similarity = cosine_similarity(word_counts(older.text), word_counts(newer.text))
    if similarity is None:
        return None
    diff = sentence_diff(older.text, newer.text)
    return Change(
        accession_number=newer.accession_number,
        previous_accession=older.accession_number,
        title=newer.title,
        similarity=similarity,
        n_sentences=diff.n_sentences,
        added=diff.added,
        removed=diff.removed,
    )


def save_changes(conn: psycopg.Connection, changes: list[Change]) -> None:
    rows = []
    for change in changes:
        rows.append((
            change.accession_number,
            change.previous_accession,
            change.title,
            change.similarity,
            change.n_sentences,
            len(change.added),
            len(change.removed),
            longest(change.added, MAX_STORED_SENTENCES),
            longest(change.removed, MAX_STORED_SENTENCES),
        ))
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO section_changes (accession_number, previous_accession, title, similarity,
                                         n_sentences, n_added, n_removed,
                                         added_sentences, removed_sentences)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (accession_number, title) DO UPDATE SET
                previous_accession = EXCLUDED.previous_accession,
                similarity = EXCLUDED.similarity,
                n_sentences = EXCLUDED.n_sentences,
                n_added = EXCLUDED.n_added,
                n_removed = EXCLUDED.n_removed,
                added_sentences = EXCLUDED.added_sentences,
                removed_sentences = EXCLUDED.removed_sentences,
                computed_at = now()
            """,
            rows,
        )


def build_changes(conn: psycopg.Connection) -> tuple[list[Change], int]:
    """Compare every year-over-year pair. Returns (changes, number of pairs skipped)."""
    sections = load_sections(conn, SECTIONS)
    changes = []
    skipped = 0
    for older, newer in find_previous(sections):
        change = compare(older, newer)
        if change is None:
            skipped += 1
            continue
        changes.append(change)

    # Rebuild from scratch, so pairs that are now skipped don't linger from an older run.
    conn.execute("DELETE FROM section_changes")
    save_changes(conn, changes)
    return changes, skipped