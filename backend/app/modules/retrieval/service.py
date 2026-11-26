"""
Retrieval Service — orchestrates dense, sparse, and hybrid search with reranking.
"""

from __future__ import annotations

import structlog

from app.core.constants import RetrievalStrategy as RetrievalStrategyEnum
from app.core.exceptions import NotFoundError
from app.modules.knowledge_bases.repository import KBRepository
from app.modules.reranking.factory import RerankerFactory
from app.modules.retrieval.dense_retrieval import DenseRetrievalStrategy
from app.modules.retrieval.hybrid_retrieval import HybridRetrievalStrategy
from app.modules.retrieval.interface import RetrievalRequest, ScoredChunk
from app.modules.retrieval.sparse_retrieval import SparseRetrievalStrategy

logger = structlog.get_logger(__name__)


class RetrievalService:
    """
    Coordinates multi-strategy retrieval, tenant isolation, and reranking.

    Features:
    - Resolves Knowledge Base defaults (top_k, threshold, hybrid weights, reranking).
    - Selects the configured strategy: DENSE, SPARSE, or HYBRID.
    - Applies second-stage cross-encoder reranking when enabled.
    - Strictly enforces org_id tenant boundaries on all queries.
    """

    def __init__(
        self,
        kb_repo: KBRepository,
        dense_strategy: DenseRetrievalStrategy,
        sparse_strategy: SparseRetrievalStrategy,
        hybrid_strategy: HybridRetrievalStrategy,
    ) -> None:
        self._kb_repo = kb_repo
        self._dense = dense_strategy
        self._sparse = sparse_strategy
        self._hybrid = hybrid_strategy

    async def retrieve(
        self,
        org_id: str,
        kb_id: str,
        query: str,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        strategy: str | None = None,
        doc_ids: list[str] | None = None,
        rerank: bool | None = None,
    ) -> list[ScoredChunk]:
        """
        Execute document retrieval for a query against a knowledge base.
        """
        # 1. Tenant & KB Validation
        kb = await self._kb_repo.find_by_id_and_org(kb_id, org_id)
        if not kb:
            raise NotFoundError("Knowledge Base", kb_id)

        # 2. Resolve parameters (explicit argument overrides KB config default)
        config = kb.retrieval_config
        resolved_top_k = top_k if top_k is not None else config.top_k
        resolved_threshold = (
            similarity_threshold if similarity_threshold is not None else config.score_threshold
        )
        resolved_strategy = (
            strategy.lower() if strategy else config.strategy.value.lower()
        )
        resolved_dense_weight = config.hybrid_dense_weight
        resolved_sparse_weight = config.hybrid_sparse_weight
        resolved_rerank = rerank if rerank is not None else config.rerank_enabled

        # 3. Build Retrieval Request
        request = RetrievalRequest(
            query=query,
            kb_id=kb_id,
            org_id=org_id,
            top_k=resolved_top_k,
            similarity_threshold=resolved_threshold,
            dense_weight=resolved_dense_weight,
            sparse_weight=resolved_sparse_weight,
            doc_ids=doc_ids,
        )

        # 4. Dispatch to Strategy
        if resolved_strategy == RetrievalStrategyEnum.DENSE.value:
            chunks = await self._dense.retrieve(request)
        elif resolved_strategy == RetrievalStrategyEnum.SPARSE.value:
            chunks = await self._sparse.retrieve(request)
        else:
            # Default to HYBRID
            chunks = await self._hybrid.retrieve(request)

        # 5. Apply Second-Stage Reranking if enabled
        if resolved_rerank and chunks:
            reranker = RerankerFactory.get_reranker(enabled=True)
            chunks = await reranker.rerank(
                query=query,
                chunks=chunks,
                top_k=resolved_top_k,
            )

        logger.info(
            "retrieval_pipeline_completed",
            org_id=org_id,
            kb_id=kb_id,
            strategy=resolved_strategy,
            reranked=resolved_rerank,
            returned_count=len(chunks),
        )
        return chunks
