"""
FastAPI dependency injection provider for RetrievalService.
"""

from __future__ import annotations

from app.infrastructure.qdrant.client import get_qdrant_client
from app.modules.embeddings.factory import EmbeddingProviderFactory
from app.modules.indexing.service import QdrantIndexingService
from app.modules.knowledge_bases.repository import KBRepository
from app.modules.retrieval.dense_retrieval import DenseRetrievalStrategy
from app.modules.retrieval.hybrid_retrieval import HybridRetrievalStrategy
from app.modules.retrieval.service import RetrievalService
from app.modules.retrieval.sparse_retrieval import SparseRetrievalStrategy


def get_retrieval_service() -> RetrievalService:
    """Instantiate RetrievalService configured with Dense, Sparse, and Hybrid strategies."""
    qdrant = get_qdrant_client()
    indexing_service = QdrantIndexingService(qdrant)
    dense_provider = EmbeddingProviderFactory.get_dense_provider()
    sparse_provider = EmbeddingProviderFactory.get_sparse_provider()

    dense_strategy = DenseRetrievalStrategy(
        embedding_provider=dense_provider,
        qdrant_wrapper=qdrant,
        indexing_service=indexing_service,
    )
    sparse_strategy = SparseRetrievalStrategy(
        sparse_provider=sparse_provider,
        qdrant_wrapper=qdrant,
        indexing_service=indexing_service,
    )
    hybrid_strategy = HybridRetrievalStrategy(
        dense_strategy=dense_strategy,
        sparse_strategy=sparse_strategy,
    )

    return RetrievalService(
        kb_repo=KBRepository(),
        dense_strategy=dense_strategy,
        sparse_strategy=sparse_strategy,
        hybrid_strategy=hybrid_strategy,
    )
