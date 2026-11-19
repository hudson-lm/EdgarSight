from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, cache_dir: Path, model_name: str = MODEL_NAME):
        # Imported here so that code which only reads the database does not have to load the model library.
        from fastembed import TextEmbedding

        # The first run downloads the model into cache_dir (data/models).
        self.model = TextEmbedding(model_name, cache_dir=str(cache_dir))

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        vectors = self.model.embed(texts, batch_size=batch_size)
        return [_normalise(v) for v in vectors]

    def embed_query(self, query: str) -> list[float]:
        vectors = self.model.embed([QUERY_PREFIX + query])
        return _normalise(next(iter(vectors)))


def _normalise(vector: np.ndarray) -> list[float]:
    """Scale to length 1, so cosine similarity is just a dot product."""
    length = float(np.linalg.norm(vector))
    if length == 0:
        return vector.astype(float).tolist()
    return (vector / length).astype(float).tolist()


def to_pgvector(vector: list[float]) -> str:
    """pgvector accepts vectors written as text: '[0.12,-0.03,...]'."""
    numbers = []
    for x in vector:
        numbers.append(f"{x:.6f}")
    return "[" + ",".join(numbers) + "]"