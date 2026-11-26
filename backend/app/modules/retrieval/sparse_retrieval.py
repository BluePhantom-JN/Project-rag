"""
Sparse Lexical Retrieval Strategy.
Queries Qdrant sparse vector space using BM25 token frequencies.
"""

from __future__ import annotations

import structlog
from qdrant_client import models

from app.infrastructure.qdrant.client import QdrantClientWrapper, get_qdrant_client
from app.modules.embeddings.interface import SparseEmbeddingProvider
from app.modules.indexing.service import QdrantIndexingService
from app.modules.retrieval.interface import RetrievalRequest, RetrievalStrategy, ScoredChunk

logger = structlog.get_logger(__name__)


class SparseRetrievalStrategy(RetrievalStrategy):
    """
    Executes lexical vector search over Qdrant 'sparse' vectors (BM25).

    Enforces:
    - Pre-filtering by org_id and kb_id for tenant boundary isolation.
    - Optional document-level filtering via doc_ids.
    """

    def __init__(
        self,
        sparse_provider: SparseEmbeddingProvider,
        qdrant_wrapper: QdrantClientWrapper | None = None,
        indexing_service: QdrantIndexingService | None = None,
    ) -> None:
        self._sparse = sparse_provider
        self._qdrant = qdrant_wrapper or get_qdrant_client()
        self._indexing = indexing_service or QdrantIndexingService(self._qdrant)

    async def retrieve(self, request: RetrievalRequest) -> list[ScoredChunk]:
        collection_name = self._indexing.get_collection_name(request.kb_id)
        if not await self._qdrant.collection_exists(collection_name):
            logger.warning("collection_not_found_for_retrieval", collection=collection_name)
            return []

        # 1. Compute query sparse representation
        sparse_vec = self._sparse.compute_sparse_vector(request.query)
        if not sparse_vec.indices:
            logger.debug("query_produced_empty_sparse_vector", query=request.query)
            return []

        # 2. Build tenant and scope filters
        must_filters: list[models.FieldCondition] = [
            models.FieldCondition(
                key="org_id",
                match=models.MatchValue(value=request.org_id),
            ),
            models.FieldCondition(
                key="kb_id",
                match=models.MatchValue(value=request.kb_id),
            ),
        ]

        if request.doc_ids:
            must_filters.append(
                models.FieldCondition(
                    key="doc_id",
                    match=models.MatchAny(any=request.doc_ids),
                )
            )

        query_filter = models.Filter(must=must_filters)

        # 3. Search Qdrant with NamedSparseVector
        points = await self._qdrant.client.search(
            collection_name=collection_name,
            query_vector=models.NamedSparseVector(
                name="sparse",
                vector=models.SparseVector(
                    indices=sparse_vec.indices,
                    values=sparse_vec.values,
                ),
            ),
            query_filter=query_filter,
            limit=request.top_k,
            with_payload=True,
        )

        results: list[ScoredChunk] = []
        for p in points:
            payload = p.payload or {}
            results.append(
                ScoredChunk(
                    chunk_id=str(p.id),
                    doc_id=payload.get("doc_id", ""),
                    kb_id=payload.get("kb_id", request.kb_id),
                    org_id=payload.get("org_id", request.org_id),
                    content=payload.get("content", ""),
                    score=float(p.score),
                    dense_score=None,
                    sparse_score=float(p.score),
                    chunk_index=payload.get("chunk_index", 0),
                    page_number=payload.get("page_number"),
                    section_heading=payload.get("section_heading"),
                    token_count=payload.get("token_count", 0),
                    metadata=payload.get("metadata", {}),
                )
            )

        logger.debug(
            "sparse_retrieval_completed",
            kb_id=request.kb_id,
            returned_count=len(results),
        )
        return results
