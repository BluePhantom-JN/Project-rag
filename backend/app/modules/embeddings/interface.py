"""
Embedding Provider interfaces for Dense and Sparse vector representations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pydantic import BaseModel, Field


class SparseVector(BaseModel):
    """Represents a sparse vector as parallel index and weight arrays."""
    indices: list[int] = Field(default_factory=list)
    values: list[float] = Field(default_factory=list)


class EmbeddingProvider(ABC):
    """Abstract interface for dense embedding models (e.g., Google text-embedding-004)."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """The dimensionality of the dense vectors produced by this model."""
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Name of the embedding model."""
        ...

    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embeddings for a batch of text chunks."""
        ...

    @abstractmethod
    async def embed_query(self, query: str) -> list[float]:
        """Generate a single dense embedding for a retrieval search query."""
        ...


class SparseEmbeddingProvider(ABC):
    """Abstract interface for sparse lexical vector generators (e.g., BM25)."""

    @abstractmethod
    def compute_sparse_vector(self, text: str) -> SparseVector:
        """Compute a single sparse vector for a document chunk or query."""
        ...

    @abstractmethod
    def compute_sparse_vectors(self, texts: list[str]) -> list[SparseVector]:
        """Compute sparse vectors for a batch of texts."""
        ...
