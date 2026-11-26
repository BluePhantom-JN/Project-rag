"""
Dense Semantic Vector Retrieval Strategy.
Queries Qdrant dense vector space using Cosine similarity.
"""

from __future__ import annotations

import structlog
from qdrant_client import models

from app.infrastructure.qdrant.client import QdrantClientWrapper, get_qdrant_client
from app.modules.embeddings.interface import EmbeddingProvider
from app.modules.indexing.service import QdrantIndexingService
from app.modules.retrieval.interface import RetrievalRequest, RetrievalStrategy, ScoredChunk

logger = structlog.get_logger(__name__)


class DenseRetrievalStrategy(RetrievalStrategy):
    """
    Executes semantic vector search over Qdrant 'dense' vectors.

    Enforces:
    - Pre-filtering by org_id and kb_id for tenant boundary isolation.
    - Optional document-level filtering via doc_ids.
    - Configurable similarity_threshold (cosine cut-off).
    """

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        qdrant_wrapper: QdrantClientWrapper | None = None,
        indexing_service: QdrantIndexingService | None = None,
    ) -> None:
        self._embeddings = embedding_provider
        self._qdrant = qdrant_wrapper or get_qdrant_client()
        self._indexing = indexing_service or QdrantIndexingService(self._qdrant)

    async def retrieve(self, request: RetrievalRequest) -> list[ScoredChunk]:
        collection_name = self._indexing.get_collection_name(request.kb_id)
        if not await self._qdrant.collection_exists(collection_name):
            logger.warning("collection_not_found_for_retrieval", collection=collection_name)
            return []

        # 1. Embed user query into dense vector
        dense_vec = await self._embeddings.embed_query(request.query)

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

        # 3. Search Qdrant
        points = await self._qdrant.client.search(
            collection_name=collection_name,
            query_vector=models.NamedVector(name="dense", vector=dense_vec),
            query_filter=query_filter,
            limit=request.top_k,
            score_threshold=request.similarity_threshold if request.similarity_threshold > 0.0 else None,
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
                    dense_score=float(p.score),
                    sparse_score=None,
                    chunk_index=payload.get("chunk_index", 0),
                    page_number=payload.get("page_number"),
                    section_heading=payload.get("section_heading"),
                    token_count=payload.get("token_count", 0),
                    metadata=payload.get("metadata", {}),
                )
            )

        logger.debug(
            "dense_retrieval_completed",
            kb_id=request.kb_id,
            returned_count=len(results),
        )
        return results
