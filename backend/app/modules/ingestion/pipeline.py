"""
Document Ingestion Pipeline — execution logic for parsing, chunking,
persisting chunks, and emitting the DocumentChunked Kafka event.
"""

from __future__ import annotations

import structlog

from app.core.constants import DocumentStatus, FileType, IngestionStage, KafkaTopic
from app.core.exceptions import EKIPException
from app.infrastructure.kafka.producer import KafkaProducerWrapper
from app.infrastructure.kafka.schemas import ChunkMetadataPayload, DocumentChunkedEvent
from app.infrastructure.object_storage.interface import ObjectStorageProvider
from app.modules.chunking.factory import ChunkerFactory
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.modules.knowledge_bases.repository import KBRepository
from app.modules.parsing.factory import ParserFactory
from app.shared.models.document import Chunk
from app.shared.utilities.ids import deterministic_chunk_id

logger = structlog.get_logger(__name__)


class DocumentProcessor:
    """Processes an uploaded document: download -> parse -> chunk -> save -> emit chunked event."""

    def __init__(
        self,
        doc_repo: DocumentRepository,
        chunk_repo: ChunkRepository,
        job_repo: IngestionJobRepository,
        kb_repo: KBRepository,
        storage: ObjectStorageProvider,
        kafka: KafkaProducerWrapper,
    ) -> None:
        self._docs = doc_repo
        self._chunks = chunk_repo
        self._jobs = job_repo
        self._kbs = kb_repo
        self._storage = storage
        self._kafka = kafka

    async def process_document(self, event_data: dict) -> list[Chunk]:
        # Accept both the flat format and the DocumentUploadedEvent schema
        # (knowledge_base_id + nested payload.file_name/file_type/storage_path).
        p = event_data.get("payload") or {}
        doc_id = event_data.get("doc_id") or event_data["document_id"]
        org_id = event_data.get("org_id") or event_data["tenant_id"]
        kb_id = event_data.get("kb_id") or event_data["knowledge_base_id"]
        filename = event_data.get("filename") or p["file_name"]
        file_type_str = event_data.get("file_type") or p["file_type"]
        s3_storage_key = event_data.get("s3_storage_key") or p["storage_path"]
        correlation_id = event_data.get("correlation_id", doc_id)

        # 1. Idempotency Check
        doc = await self._docs.find_by_id_and_org(doc_id, org_id)
        if not doc:
            raise EKIPException(f"Document '{doc_id}' not found in MongoDB")

        if doc.processing_status in (DocumentStatus.CHUNKED, DocumentStatus.INDEXED):
            logger.info("Document already processed to or past CHUNKED stage — skipping (idempotent)", doc_id=doc_id)
            return await self._chunks.find_by_document(doc_id, org_id)

        # 2. Update status -> PARSING
        await self._docs.update_status(doc_id, org_id, DocumentStatus.PARSING)
        job = await self._jobs.find_latest_by_doc(doc_id, org_id)
        if job:
            await self._jobs.update_job(job.id, IngestionStage.PARSE, DocumentStatus.PARSING)

        # 3. Download bytes from storage
        file_bytes = await self._storage.download(s3_storage_key)

        # 4. Parse document
        file_type = FileType(file_type_str.lower())
        parser = ParserFactory.get_parser(file_type)
        parsed_doc = await parser.parse(file_bytes, filename)

        # 5. Fetch KB chunking configuration
        kb = await self._kbs.find_by_id_and_org(kb_id, org_id)
        chunk_size = kb.chunking_config.chunk_size if kb else 512
        chunk_overlap = kb.chunking_config.chunk_overlap if kb else 64
        strategy = kb.chunking_config.strategy if kb else "recursive"

        # 6. Chunk text
        chunker = ChunkerFactory.get_chunker(strategy)
        raw_chunks = chunker.chunk(parsed_doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        # 7. Convert to domain Chunk models with deterministic IDs
        domain_chunks: list[Chunk] = []
        event_chunk_payloads: list[ChunkMetadataPayload] = []

        for rc in raw_chunks:
            c_id = deterministic_chunk_id(
                org_id=org_id,
                kb_id=kb_id,
                doc_id=doc_id,
                chunk_index=rc.chunk_index,
                processing_version=doc.processing_version,
            )
            domain_chunks.append(
                Chunk(
                    id=c_id,
                    org_id=org_id,
                    kb_id=kb_id,
                    doc_id=doc_id,
                    chunk_index=rc.chunk_index,
                    content=rc.content,
                    token_count=rc.token_count,
                    page_number=rc.page_number,
                    section_heading=rc.section_heading,
                    metadata=rc.metadata,
                )
            )
            event_chunk_payloads.append(
                ChunkMetadataPayload(
                    chunk_id=c_id,
                    chunk_index=rc.chunk_index,
                    page_number=rc.page_number,
                    token_count=rc.token_count,
                    content=rc.content,
                )
            )

        # 8. Store Chunks in MongoDB
        # Delete any previous chunks for this document if re-running
        await self._chunks.delete_by_document(doc_id, org_id)
        await self._chunks.insert_chunks(domain_chunks)

        # 9. Update Document status -> CHUNKED
        await self._docs.update_status(
            doc_id=doc_id,
            org_id=org_id,
            status=DocumentStatus.CHUNKED,
            total_pages=parsed_doc.total_pages,
            total_chunks=len(domain_chunks),
        )

        if kb:
            await self._kbs.increment_stats(kb_id, org_id, chunks_delta=len(domain_chunks))

        # 10. Publish DocumentChunkedEvent to Kafka
        chunked_event = DocumentChunkedEvent(
            tenant_id=org_id,
            knowledge_base_id=kb_id,
            document_id=doc_id,
            job_id=job.id if job else "",
            correlation_id=correlation_id,
            payload=DocumentChunkedEvent.Payload(
                chunk_count=len(domain_chunks),
                chunking_strategy=strategy if isinstance(strategy, str) else strategy.value,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                chunks=event_chunk_payloads,
            ),
        )

        await self._kafka.publish(
            topic=KafkaTopic.DOCUMENT_CHUNKED,
            key=doc_id,
            value=chunked_event.model_dump(mode="json"),
        )

        # 11. Update Job status
        if job:
            await self._jobs.update_job(job.id, IngestionStage.CHUNK, DocumentStatus.CHUNKED)

        logger.info(
            "Document parsed and chunked successfully",
            doc_id=doc_id,
            total_pages=parsed_doc.total_pages,
            total_chunks=len(domain_chunks),
        )
        return domain_chunks
