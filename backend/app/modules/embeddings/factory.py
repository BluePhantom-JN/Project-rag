"""
Embedding Provider Factory.
Instantiates the appropriate Dense and Sparse embedding providers based on configuration.
"""

from __future__ import annotations

from app.core.config import settings
from app.modules.embeddings.bm25_provider import BM25SparseProvider
from app.modules.embeddings.gemini_provider import GeminiEmbeddingProvider
from app.modules.embeddings.interface import EmbeddingProvider, SparseEmbeddingProvider
from app.modules.embeddings.mock_provider import MockEmbeddingProvider


class EmbeddingProviderFactory:
    """Factory to create embedding providers for dense and sparse retrieval."""

    @staticmethod
    def get_dense_provider(
        provider_name: str | None = None,
        model_name: str | None = None,
        dimensions: int | None = None,
    ) -> EmbeddingProvider:
        """
        Resolve dense embedding provider.
        If provider_name is 'mock' or app is in test mode with mock requested,
        returns MockEmbeddingProvider; otherwise GeminiEmbeddingProvider.
        """
        target_provider = (provider_name or "").lower()

        if target_provider == "mock" or (settings.is_test and target_provider == "mock"):
            return MockEmbeddingProvider(
                dimension=dimensions or settings.default_embedding_dimensions,
                model_name=model_name or "mock-embedding-004",
            )

        return GeminiEmbeddingProvider(
            model_name=model_name or settings.default_embedding_model,
            dimensions=dimensions or settings.default_embedding_dimensions,
        )

    @staticmethod
    def get_sparse_provider(k1: float = 1.2) -> SparseEmbeddingProvider:
        """Resolve sparse lexical vector provider."""
        return BM25SparseProvider(k1=k1)
