"""
Embeddings module: dense and sparse vector generation.
"""

from app.modules.embeddings.bm25_provider import BM25SparseProvider
from app.modules.embeddings.factory import EmbeddingProviderFactory
from app.modules.embeddings.gemini_provider import GeminiEmbeddingProvider
from app.modules.embeddings.interface import EmbeddingProvider, SparseEmbeddingProvider, SparseVector
from app.modules.embeddings.mock_provider import MockEmbeddingProvider

__all__ = [
    "EmbeddingProvider",
    "SparseEmbeddingProvider",
    "SparseVector",
    "BM25SparseProvider",
    "GeminiEmbeddingProvider",
    "MockEmbeddingProvider",
    "EmbeddingProviderFactory",
]
