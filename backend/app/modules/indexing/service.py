"""
Qdrant Vector Indexing Service.
Manages vector collections, payload indexing, batch point upserts, and deletions.
"""

from __future__ import annotations

import structlog
from qdrant_client import models
from qdrant_client.models import Distance, SparseVectorParams, VectorParams

from app.infrastructure.qdrant.client import QdrantClientWrapper, get_qdrant_client
from app.modules.embeddings.interface import SparseVector
from app.shared.models.document import Chunk

logger = structlog.get_logger(__name__)


class QdrantIndexingService:
    """
    Manages vector storage in Qdrant with hybrid indexing (dense semantic + sparse BM25).

    Guarantees:
    - Multi-tenant isolation: every point contains org_id and kb_id payload fields.
    - Payload indexes on org_id, doc_id, and kb_id for accelerated filtered retrieval.
    - Idempotent upserts: deterministic UUIDv5 chunk IDs prevent duplicate point creation.
    - Atomic document removal: delete points filtered by BOTH doc_id and org_id.
    """

    def __init__(self, qdrant_wrapper: QdrantClientWrapper | None = None) -> None:
        self._qdrant = qdrant_wrapper or get_qdrant_client()

    @property
    def client(self):
        return self._qdrant.client

    def get_collection_name(self, kb_id: str) -> str:
        """Derive standard Qdrant collection name from knowledge base ID."""
        return f"kb_{kb_id}"

    async def ensure_collection(self, kb_id: str, dimensions: int = 768) -> str:
        """
        Ensure Qdrant collection exists with dense and sparse vector configurations.
        Creates payload indexes for tenant and document filtering.
        """
        collection_name = self.get_collection_name(kb_id)
        exists = await self._qdrant.collection_exists(collection_name)

        if not exists:
            await self.client.create_collection(
                collection_name=collection_name,
                vectors_config={
                    "dense": VectorParams(size=dimensions, distance=Distance.COSINE)
                },
                sparse_vectors_config={
                    "sparse": SparseVectorParams()
                },
            )
            logger.info(
                "qdrant_collection_created",
                collection=collection_name,
                dimensions=dimensions,
            )

            # Create payload indexes on critical multi-tenant filter fields
            for field in ["org_id", "kb_id", "doc_id"]:
                try:
                    await self.client.create_payload_index(
                        collection_name=collection_name,
                        field_name=field,
                        field_schema=models.PayloadSchemaType.KEYWORD,
                        wait=True,
                    )
                except Exception as exc:
                    logger.warning(
                        "payload_index_creation_skipped",
                        collection=collection_name,
                        field=field,
                        error=str(exc),
                    )

        return collection_name

    async def upsert_chunks(
        self,
        kb_id: str,
        chunks: list[Chunk],
        dense_vectors: list[list[float]],
        sparse_vectors: list[SparseVector],
    ) -> int:
        """
        Batch upsert chunks as hybrid vector points in Qdrant.
        """
        if not chunks:
            return 0

        if len(chunks) != len(dense_vectors) or len(chunks) != len(sparse_vectors):
            raise ValueError(
                f"Count mismatch: {len(chunks)} chunks, {len(dense_vectors)} dense vectors, "
                f"{len(sparse_vectors)} sparse vectors"
            )

        collection_name = await self.ensure_collection(kb_id)

        points = [
            models.PointStruct(
                id=chunk.id,
                vector={
                    "dense": dense_vec,
                    "sparse": models.SparseVector(
                        indices=sparse_vec.indices,
                        values=sparse_vec.values,
                    ),
                },
                payload={
                    "chunk_id": chunk.id,
                    "org_id": chunk.org_id,
                    "kb_id": chunk.kb_id,
                    "doc_id": chunk.doc_id,
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "page_number": chunk.page_number,
                    "section_heading": chunk.section_heading,
                    "token_count": chunk.token_count,
                    "metadata": chunk.metadata,
                },
            )
            for chunk, dense_vec, sparse_vec in zip(chunks, dense_vectors, sparse_vectors)
        ]

        await self.client.upsert(
            collection_name=collection_name,
            points=points,
            wait=True,
        )

        logger.info(
            "qdrant_chunks_indexed",
            collection=collection_name,
            count=len(points),
        )
        return len(points)

    async def delete_document_points(self, kb_id: str, doc_id: str, org_id: str) -> None:
        """
        Delete all indexed points belonging to a document within an organization.
        Enforces tenant isolation by always including org_id in the filter.
        """
        collection_name = self.get_collection_name(kb_id)
        if not await self._qdrant.collection_exists(collection_name):
            return

        delete_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="doc_id",
                    match=models.MatchValue(value=doc_id),
                ),
                models.FieldCondition(
                    key="org_id",
                    match=models.MatchValue(value=org_id),
                ),
            ]
        )

        await self.client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(filter=delete_filter),
            wait=True,
        )
        logger.info(
            "qdrant_document_points_deleted",
            collection=collection_name,
            doc_id=doc_id,
            org_id=org_id,
        )

    async def delete_kb_collection(self, kb_id: str) -> bool:
        """Delete entire Qdrant collection when a knowledge base is removed."""
        collection_name = self.get_collection_name(kb_id)
        if await self._qdrant.collection_exists(collection_name):
            await self.client.delete_collection(collection_name=collection_name)
            logger.info("qdrant_collection_deleted", collection=collection_name)
            return True
        return False
