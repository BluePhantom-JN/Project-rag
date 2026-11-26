"""
Embedding & Indexing Pipeline — processes chunked documents, generates
dense embeddings (Gemini) and sparse lexical vectors (BM25), indexes them
into Qdrant, updates MongoDB document/job records, and publishes completion events.
"""

from __future__ import annotations

import structlog

from app.core.constants import DocumentStatus, IngestionStage, KafkaTopic
from app.core.exceptions import EKIPException
from app.infrastructure.kafka.producer import KafkaProducerWrapper
from app.infrastructure.kafka.schemas import DocumentIndexingCompletedEvent, DocumentProcessingFailedEvent
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.modules.embeddings.interface import EmbeddingProvider, SparseEmbeddingProvider
from app.modules.indexing.service import QdrantIndexingService

logger = structlog.get_logger(__name__)


class EmbeddingProcessor:
    """
    Executes the embedding and vector indexing pipeline for a chunked document:
      1. Idempotency validation (prevent duplicate indexing).
      2. Status transition -> EMBEDDING.
      3. Retrieve chunks from MongoDB.
      4. Compute dense embeddings via Gemini API (or Mock).
      5. Compute sparse lexical vectors via BM25.
      6. Ensure Qdrant collection and payload indexes exist.
      7. Upsert hybrid vector points to Qdrant.
      8. Status transition -> INDEXED.
      9. Publish DocumentIndexingCompletedEvent.
    """

    def __init__(
        self,
        doc_repo: DocumentRepository,
        chunk_repo: ChunkRepository,
        job_repo: IngestionJobRepository,
        indexing_service: QdrantIndexingService,
        dense_provider: EmbeddingProvider,
        sparse_provider: SparseEmbeddingProvider,
        kafka: KafkaProducerWrapper,
    ) -> None:
        self._docs = doc_repo
        self._chunks = chunk_repo
        self._jobs = job_repo
        self._indexing = indexing_service
        self._dense = dense_provider
        self._sparse = sparse_provider
        self._kafka = kafka

    async def process_chunks(self, event_data: dict) -> int:
        """
        Process a DocumentChunked event: generate embeddings and index in Qdrant.
        Accepts dict containing either top-level or payload-nested fields.
        """
        doc_id = event_data.get("document_id") or event_data.get("doc_id")
        org_id = event_data.get("tenant_id") or event_data.get("org_id")
        kb_id = event_data.get("knowledge_base_id") or event_data.get("kb_id")
        job_id = event_data.get("job_id")
        correlation_id = event_data.get("correlation_id", str(doc_id))

        if not doc_id or not org_id or not kb_id:
            raise EKIPException(f"Missing required identifiers in event: {event_data}")

        # 1. Idempotency Check
        doc = await self._docs.find_by_id_and_org(doc_id, org_id)
        if not doc:
            raise EKIPException(f"Document '{doc_id}' not found in MongoDB")

        if doc.processing_status == DocumentStatus.INDEXED:
            logger.info("document_already_indexed_skipping", doc_id=doc_id)
            return doc.total_chunks

        # Fetch job
        job = None
        if job_id:
            job = await self._jobs.find_by_id(job_id)
        if not job:
            job = await self._jobs.find_latest_by_doc(doc_id, org_id)

        try:
            # 2. Update status -> EMBEDDING
            await self._docs.update_status(doc_id, org_id, DocumentStatus.EMBEDDING)
            if job:
                await self._jobs.update_job(job.id, IngestionStage.EMBED, DocumentStatus.EMBEDDING)

            # 3. Load chunks from MongoDB
            chunks = await self._chunks.find_by_document(doc_id, org_id)
            if not chunks:
                logger.warning("no_chunks_found_for_embedding", doc_id=doc_id)
                await self._docs.update_status(
                    doc_id, org_id, DocumentStatus.INDEXED, total_chunks=0
                )
                return 0

            # 4. Generate Dense Embeddings
            chunk_texts = [c.content for c in chunks]
            dense_vectors = await self._dense.embed_texts(chunk_texts)

            # 5. Generate Sparse Lexical Vectors (BM25)
            sparse_vectors = self._sparse.compute_sparse_vectors(chunk_texts)

            # 6. Ensure Qdrant Collection & Payload Indexes
            await self._indexing.ensure_collection(kb_id, dimensions=self._dense.dimension)

            # 7. Upsert hybrid vector points to Qdrant
            indexed_count = await self._indexing.upsert_chunks(
                kb_id=kb_id,
                chunks=chunks,
                dense_vectors=dense_vectors,
                sparse_vectors=sparse_vectors,
            )

            # 8. Update status -> INDEXED
            await self._docs.update_status(
                doc_id=doc_id,
                org_id=org_id,
                status=DocumentStatus.INDEXED,
                total_chunks=indexed_count,
            )
            if job:
                await self._jobs.update_job(
                    job.id,
                    IngestionStage.INDEX,
                    DocumentStatus.INDEXED,
                    completed=True,
                )

            safe_job_id = job.id if (job and isinstance(getattr(job, "id", None), str)) else ""
            # 9. Publish DocumentIndexingCompletedEvent
            completed_event = DocumentIndexingCompletedEvent(
                tenant_id=org_id,
                knowledge_base_id=kb_id,
                document_id=doc_id,
                job_id=safe_job_id,
                correlation_id=correlation_id,
                payload=DocumentIndexingCompletedEvent.Payload(
                    indexed_chunk_count=indexed_count,
                    collection_name=self._indexing.get_collection_name(kb_id),
                ),
            )

            await self._kafka.publish(
                topic=KafkaTopic.DOCUMENT_INDEXING_COMPLETED,
                key=doc_id,
                value=completed_event.model_dump(mode="json"),
            )

            logger.info(
                "document_indexing_pipeline_completed",
                doc_id=doc_id,
                kb_id=kb_id,
                org_id=org_id,
                indexed_count=indexed_count,
            )
            return indexed_count

        except Exception as exc:
            logger.error("embedding_pipeline_failed", doc_id=doc_id, error=str(exc))
            # Mark document and job as FAILED
            await self._docs.update_status(
                doc_id=doc_id,
                org_id=org_id,
                status=DocumentStatus.FAILED,
                error_message=str(exc),
            )
            if job:
                await self._jobs.update_job(
                    job.id,
                    IngestionStage.EMBED,
                    DocumentStatus.FAILED,
                    error_message=str(exc),
                    completed=True,
                )

            # Publish Failure Event
            try:
                safe_job_id = job.id if (job and isinstance(getattr(job, "id", None), str)) else ""
                failure_event = DocumentProcessingFailedEvent(
                    tenant_id=org_id,
                    knowledge_base_id=kb_id,
                    document_id=doc_id,
                    job_id=safe_job_id,
                    correlation_id=correlation_id,
                    payload=DocumentProcessingFailedEvent.Payload(
                        stage=IngestionStage.EMBED.value,
                        error_message=str(exc),
                        is_retryable=True,
                    ),
                )
                await self._kafka.publish(
                    topic=KafkaTopic.DOCUMENT_PROCESSING_FAILED,
                    key=doc_id,
                    value=failure_event.model_dump(mode="json"),
                )
            except Exception as publish_exc:
                logger.error("failed_to_publish_failure_event", error=str(publish_exc))

            raise
