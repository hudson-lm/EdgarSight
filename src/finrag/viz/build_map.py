"""Squeeze every chunk embedding from 384 numbers to 2 (x, y) for the map page.

To run:  python -m finrag.viz.build_map

Uses UMAP, which tries to keep chunks that are close in the 384-number space
close on the 2D map as well. Takes about 1 to 3 minutes for ~37,000 chunks.
"""
from __future__ import annotations

import logging
import time

import numpy as np
import psycopg

from finrag.db.connection import connect
from finrag.embeddings import DIMENSIONS

log = logging.getLogger(__name__)

# Fixed seed: the same data always gives the same picture (useful for a README
# screenshot). The cost is that UMAP then runs on one CPU core only.
RANDOM_SEED = 42


def parse_vector(text: str) -> np.ndarray:
    """pgvector returns '[0.12,-0.03,...]' as text; turn it into a numpy array."""
    numbers = text.strip("[]").split(",")
    return np.array(numbers, dtype=np.float32)


def load_embeddings(conn: psycopg.Connection) -> tuple[list[int], np.ndarray]:
    rows = conn.execute("SELECT id, embedding::text FROM chunks ORDER BY id").fetchall()

    chunk_ids = []
    vectors = np.empty((len(rows), DIMENSIONS), dtype=np.float32)
    for position, (chunk_id, vector_text) in enumerate(rows):
        chunk_ids.append(chunk_id)
        vectors[position] = parse_vector(vector_text)
    return chunk_ids, vectors


def project_to_2d(vectors: np.ndarray, seed: int = RANDOM_SEED) -> np.ndarray:
    """Return an array with one (x, y) row per vector."""
    import umap  # imported here: it is slow to import and only needed for this step

    reducer = umap.UMAP(
        n_neighbors=15,    # how many neighbours define "local" structure
        min_dist=0.1,      # how tightly points may be packed together
        metric="cosine",   # same distance as our search
        random_state=seed,
    )
    return reducer.fit_transform(vectors)


def save_coordinates(conn: psycopg.Connection, chunk_ids: list[int], coords: np.ndarray) -> None:
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE chunk_map")
        with cur.copy("COPY chunk_map (chunk_id, x, y) FROM STDIN") as copy:
            for chunk_id, (x, y) in zip(chunk_ids, coords):
                copy.write_row((chunk_id, float(x), float(y)))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    with connect(autocommit=True) as conn:
        chunk_ids, vectors = load_embeddings(conn)
        log.info("Loaded %d embeddings", len(chunk_ids))
        if not chunk_ids:
            log.error("No chunks yet. Run python -m finrag.chunking.loader first.")
            return

        started = time.monotonic()
        log.info("Running UMAP (this takes a few minutes)...")
        coords = project_to_2d(vectors)
        log.info("UMAP done in %.0f seconds", time.monotonic() - started)

        save_coordinates(conn, chunk_ids, coords)
        log.info("Saved %d map positions to chunk_map", len(chunk_ids))


if __name__ == "__main__":
    main()