"""
Retrieval Module.
"""

from app.modules.retrieval.dense_retrieval import DenseRetrievalStrategy
from app.modules.retrieval.hybrid_retrieval import HybridRetrievalStrategy
from app.modules.retrieval.interface import RetrievalRequest, RetrievalStrategy, ScoredChunk
from app.modules.retrieval.rrf import reciprocal_rank_fusion
from app.modules.retrieval.service import RetrievalService
from app.modules.retrieval.sparse_retrieval import SparseRetrievalStrategy

__all__ = [
    "ScoredChunk",
    "RetrievalRequest",
    "RetrievalStrategy",
    "DenseRetrievalStrategy",
    "SparseRetrievalStrategy",
    "HybridRetrievalStrategy",
    "reciprocal_rank_fusion",
    "RetrievalService",
]
