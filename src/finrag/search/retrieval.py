"""Find the chunks most relevant to a question: vector, keyword or hybrid search."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg

from finrag.embeddings import Embedder, to_pgvector
from finrag.search.filters import SearchFilters, build_where
from finrag.search.fusion import reciprocal_rank_fusion

# How many results each search method returns before they are combined.
# More candidates give fusion more to work with, at a small cost in speed.
CANDIDATES = 50

# Every query starts from these joins, so filters can use c, f and s.
BASE_JOINS = """
    FROM chunks ch
    JOIN filing_sections s ON s.id = ch.section_id
    JOIN filings f ON f.accession_number = s.accession_number
    JOIN companies c ON c.cik = f.cik
"""


@dataclass(frozen=True)
class SearchResult:
    chunk_id: int
    score: float
    vector_rank: int | None 
    keyword_rank: int | None
    ticker: str
    form: str
    filing_date: date
    part: str
    item: str
    title: str
    accession_number: str
    url: str
    char_start: int
    char_end: int
    text: str

    @property
    def citation(self) -> str:
        return (
            f"{self.ticker} {self.form} filed {self.filing_date}, "
            f"Part {self.part} Item {self.item} ({self.title}), "
            f"characters {self.char_start:,} to {self.char_end:,}"
        )


# ---------- the two search methods ----------

def vector_search(
    conn: psycopg.Connection,
    query_vector: list[float],
    filters: SearchFilters,
    limit: int = CANDIDATES,
) -> list[int]:
    """Chunk IDs closest in meaning to the query, best first."""
    where, params = build_where(filters)
    vector_text = to_pgvector(query_vector)

    sql = f"""
        SELECT ch.id, ch.embedding <=> %s::vector AS distance
        {BASE_JOINS}
        WHERE {where}
        ORDER BY ch.embedding <=> %s::vector
        LIMIT %s
    """
    with conn.transaction():
        
        conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        rows = conn.execute(sql, [vector_text, *params, vector_text, limit]).fetchall()

    rows.sort(key=lambda row: row[1])  # smallest distance first
    ids = []
    for chunk_id, _distance in rows:
        ids.append(chunk_id)
    return ids


def keyword_search(
    conn: psycopg.Connection,
    query: str,
    filters: SearchFilters,
    limit: int = CANDIDATES,
) -> list[int]:
    """Chunk IDs that share the most words with the query, best first.

    plainto_tsquery turns "supply chain risks" into 'suppli' & 'chain' & 'risk'
    (lowercased, stemmed, without stop words like "the").

    Matching uses OR (any of the words), so a natural question still finds
    something. But OR alone ranks badly: for "Vision Pro", a chunk that says
    "Pro" ten times (MacBook Pro, iPad Pro, ...) outscores the one chunk that
    actually says "Apple Vision Pro". So results are sorted in three tiers:

      1. chunks containing the exact phrase ("vision" right before "pro")
      2. chunks containing all the words, anywhere
      3. everything else that matches any word
    and within each tier by ts_rank_cd (more matches, closer together = higher).
    """
    where, params = build_where(filters)

    sql = f"""
        WITH q AS (
            SELECT
                replace(plainto_tsquery('english', %s)::text, '&', '|')::tsquery AS any_words,
                plainto_tsquery('english', %s) AS all_words,
                phraseto_tsquery('english', %s) AS phrase
        )
        SELECT ch.id
        {BASE_JOINS}
        CROSS JOIN q
        WHERE ch.tsv @@ q.any_words
          AND {where}
        ORDER BY
            (ch.tsv @@ q.phrase) DESC,
            (ch.tsv @@ q.all_words) DESC,
            ts_rank_cd(ch.tsv, q.any_words) DESC
        LIMIT %s
    """
    rows = conn.execute(sql, [query, query, query, *params, limit]).fetchall()

    ids = []
    for row in rows:
        ids.append(row[0])
    return ids


# ---------- putting it together ----------

def _load_results(
    conn: psycopg.Connection,
    scored: list[tuple[int, float]],
    vector_ids: list[int],
    keyword_ids: list[int],
) -> list[SearchResult]:
    """Fetch the details for the chosen chunk IDs, keeping the given order."""
    if not scored:
        return []

    chunk_ids = []
    for chunk_id, _score in scored:
        chunk_ids.append(chunk_id)

    rows = conn.execute(
        f"""
        SELECT ch.id, c.ticker, f.form, f.filing_date, s.part, s.item, s.title,
               f.accession_number, f.url, ch.char_start, ch.char_end, ch.text
        {BASE_JOINS}
        WHERE ch.id = ANY(%s)
        """,
        [chunk_ids],
    ).fetchall()

    details = {}
    for row in rows:
        details[row[0]] = row

    # Position in each list, for explaining why a result was found.
    vector_rank = {}
    for position, chunk_id in enumerate(vector_ids, start=1):
        vector_rank[chunk_id] = position
    keyword_rank = {}
    for position, chunk_id in enumerate(keyword_ids, start=1):
        keyword_rank[chunk_id] = position

    results = []
    for chunk_id, score in scored:
        row = details[chunk_id]
        results.append(
            SearchResult(
                chunk_id=chunk_id,
                score=score,
                vector_rank=vector_rank.get(chunk_id),
                keyword_rank=keyword_rank.get(chunk_id),
                ticker=row[1],
                form=row[2],
                filing_date=row[3],
                part=row[4],
                item=row[5],
                title=row[6],
                accession_number=row[7],
                url=row[8],
                char_start=row[9],
                char_end=row[10],
                text=row[11],
            )
        )
    return results


def search(
    conn: psycopg.Connection,
    embedder: Embedder,
    query: str,
    filters: SearchFilters | None = None,
    mode: str = "hybrid",
    limit: int = 8,
) -> list[SearchResult]:
    """Search the filings. mode is "hybrid" (default), "vector" or "keyword"."""
    if filters is None:
        filters = SearchFilters()

    vector_ids: list[int] = []
    keyword_ids: list[int] = []

    if mode in ("hybrid", "vector"):
        query_vector = embedder.embed_query(query)
        vector_ids = vector_search(conn, query_vector, filters)
    if mode in ("hybrid", "keyword"):
        keyword_ids = keyword_search(conn, query, filters)

    if mode == "hybrid":
        scored = reciprocal_rank_fusion([vector_ids, keyword_ids])
    elif mode == "vector":
        scored = reciprocal_rank_fusion([vector_ids])
    elif mode == "keyword":
        scored = reciprocal_rank_fusion([keyword_ids])
    else:
        raise ValueError(f"Unknown search mode: {mode!r}")

    return _load_results(conn, scored[:limit], vector_ids, keyword_ids)