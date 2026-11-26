"""
Mock Embedding Provider for isolated unit and integration testing.
Generates deterministic, normalized float vectors based on text hash.
"""

from __future__ import annotations

import hashlib
import math
from app.modules.embeddings.interface import EmbeddingProvider


class MockEmbeddingProvider(EmbeddingProvider):
    """Generates deterministic pseudo-vectors without calling external APIs."""

    def __init__(self, dimension: int = 768, model_name: str = "mock-embedding-004") -> None:
        self._dim = dimension
        self._model = model_name

    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def model_name(self) -> str:
        return self._model

    def _generate_vector(self, text: str) -> list[float]:
        # Generate seed from md5
        h = hashlib.sha256(text.encode("utf-8")).digest()
        vec = []
        for i in range(self._dim):
            byte_val = h[i % len(h)]
            # normalize to [-1.0, 1.0]
            val = ((byte_val / 255.0) * 2.0) - 1.0 + (i * 0.001)
            vec.append(val)

        # L2-normalize vector
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [round(x / norm, 6) for x in vec]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._generate_vector(t) for t in texts]

    async def embed_query(self, query: str) -> list[float]:
        return self._generate_vector(query)
