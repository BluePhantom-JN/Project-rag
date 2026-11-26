"""
Hybrid Vector Retrieval Strategy.
Combines Dense Semantic and Sparse BM25 retrieval via Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import asyncio
import structlog

from app.modules.retrieval.dense_retrieval import DenseRetrievalStrategy
from app.modules.retrieval.interface import RetrievalRequest, RetrievalStrategy, ScoredChunk
from app.modules.retrieval.rrf import reciprocal_rank_fusion
from app.modules.retrieval.sparse_retrieval import SparseRetrievalStrategy

logger = structlog.get_logger(__name__)


class HybridRetrievalStrategy(RetrievalStrategy):
    """
    Executes hybrid retrieval:
      1. Parallel execution of Dense semantic ANN search and Sparse lexical search.
      2. Oversampling (top_k * 2) to build a wide candidate pool.
      3. Reciprocal Rank Fusion (RRF) with configurable dense/sparse weights.
    """

    def __init__(
        self,
        dense_strategy: DenseRetrievalStrategy,
        sparse_strategy: SparseRetrievalStrategy,
        rrf_k: int = 60,
    ) -> None:
        self._dense = dense_strategy
        self._sparse = sparse_strategy
        self._rrf_k = rrf_k

    async def retrieve(self, request: RetrievalRequest) -> list[ScoredChunk]:
        # Oversample each leg to ensure sufficient overlap for RRF
        candidate_pool_size = max(request.top_k * 2, 20)
        oversampled_request = request.model_copy(update={"top_k": candidate_pool_size})

        # Run dense and sparse searches concurrently
        dense_task = self._dense.retrieve(oversampled_request)
        sparse_task = self._sparse.retrieve(oversampled_request)

        dense_candidates, sparse_candidates = await asyncio.gather(
            dense_task, sparse_task, return_exceptions=False
        )

        logger.debug(
            "hybrid_retrieval_candidates_fetched",
            dense_count=len(dense_candidates),
            sparse_count=len(sparse_candidates),
            dense_weight=request.dense_weight,
            sparse_weight=request.sparse_weight,
        )

        ranked_lists = [
            (dense_candidates, request.dense_weight),
            (sparse_candidates, request.sparse_weight),
        ]

        fused_chunks = reciprocal_rank_fusion(
            ranked_lists=ranked_lists,
            k=self._rrf_k,
            top_k=request.top_k,
        )

        logger.info(
            "hybrid_retrieval_fused_completed",
            kb_id=request.kb_id,
            returned_count=len(fused_chunks),
        )
        return fused_chunks
