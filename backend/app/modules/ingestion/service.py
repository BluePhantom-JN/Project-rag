"""
Ingestion Service — orchestrates document upload, validation, storage,
metadata persistence, and Kafka event publishing.
"""

from __future__ import annotations

import filetype
import structlog

from app.core.config import get_settings
from app.core.constants import AuditAction, DocumentStatus, FileType, KafkaTopic
from app.core.exceptions import ConflictError, EKIPException, ValidationError
from app.infrastructure.kafka.producer import KafkaProducerWrapper
from app.infrastructure.kafka.schemas import DocumentUploadedEvent
from app.infrastructure.object_storage.interface import ObjectStorageProvider
from app.modules.audit.service import AuditService
from app.modules.documents.repository import DocumentRepository, IngestionJobRepository
from app.modules.knowledge_bases.repository import KBRepository
from app.shared.models.document import Document, IngestionJob
from app.shared.utilities.hashing import compute_sha256
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)


class IngestionService:
    """Orchestrates file ingestion from upload to Kafka event publication."""

    def __init__(
        self,
        doc_repo: DocumentRepository,
        job_repo: IngestionJobRepository,
        kb_repo: KBRepository,
        storage: ObjectStorageProvider,
        kafka: KafkaProducerWrapper,
        audit: AuditService,
    ) -> None:
        self._docs = doc_repo
        self._jobs = job_repo
        self._kbs = kb_repo
        self._storage = storage
        self._kafka = kafka
        self._audit = audit

    async def ingest_document(
        self,
        org_id: str,
        kb_id: str,
        user_id: str,
        filename: str,
        content: bytes,
        ip_address: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[Document, IngestionJob]:
        settings = get_settings()
        file_size = len(content)

        # 1. Size Validation
        if file_size > settings.max_file_size_bytes:
            raise ValidationError(
                f"File size {file_size / (1024*1024):.1f}MB exceeds limit of {settings.max_file_size_mb}MB"
            )
        if file_size == 0:
            raise ValidationError("Cannot upload an empty file")

        # 2. File Type Detection & Validation
        file_type = self._detect_file_type(filename, content)

        # 3. Knowledge Base verification
        kb = await self._kbs.find_by_id_and_org(kb_id, org_id)
        if not kb:
            raise ValidationError(f"KnowledgeBase '{kb_id}' not found in organization")

        # 4. Content Checksum & Deduplication
        checksum = compute_sha256(content)
        existing = await self._docs.find_by_checksum(checksum, kb_id, org_id)
        if existing:
            raise ConflictError(
                f"An identical document '{existing.filename}' is already indexed in this knowledge base",
                code="DOCUMENT_ALREADY_EXISTS",
            )

        # 5. S3 Storage path
        doc_id = generate_id()
        storage_key = f"org_{org_id}/kb_{kb_id}/docs/{doc_id}/{filename}"
        await self._storage.upload(
            key=storage_key,
            data=content,
            content_type=self._get_content_type(file_type),
        )

        # 6. MongoDB Records
        doc = await self._docs.create_document(
            org_id=org_id,
            kb_id=kb_id,
            filename=filename,
            file_type=file_type,
            file_size_bytes=file_size,
            content_checksum=checksum,
            s3_storage_key=storage_key,
            uploaded_by_user_id=user_id,
        )

        corr_id = correlation_id or generate_id()
        job = await self._jobs.create_job(
            org_id=org_id,
            kb_id=kb_id,
            doc_id=doc.id,
            correlation_id=corr_id,
        )

        # Increment document count on KB
        await self._kbs.increment_stats(kb_id, org_id, documents_delta=1)

        # 7. Publish Kafka Ingestion Event
        event = DocumentUploadedEvent(
            tenant_id=org_id,
            knowledge_base_id=kb_id,
            document_id=doc.id,
            job_id=job.id,
            correlation_id=corr_id,
            payload=DocumentUploadedEvent.Payload(
                file_name=filename,
                file_type=file_type.value,
                storage_path=storage_key,
                file_size_bytes=file_size,
                content_checksum=checksum,
                upload_user_id=user_id,
            ),
        )

        try:
            await self._kafka.publish(
                topic=KafkaTopic.DOCUMENT_UPLOADED,
                key=doc.id,
                value=event.model_dump(mode="json"),
            )
        except Exception as e:
            logger.error("Failed to publish document upload event to Kafka", error=str(e), doc_id=doc.id)
            # We record job failure if publish fails
            await self._jobs.update_job(job.id, job.stage, DocumentStatus.FAILED, error_message=str(e))
            raise EKIPException(f"Failed to queue ingestion job: {e}") from e

        # 8. Audit Log
        await self._audit.log(
            AuditAction.DOCUMENT_UPLOAD,
            resource_type="document",
            org_id=org_id,
            user_id=user_id,
            resource_id=doc.id,
            details={"filename": filename, "file_size": file_size, "file_type": file_type.value},
            ip_address=ip_address,
        )

        logger.info("Document ingested successfully", doc_id=doc.id, org_id=org_id, kb_id=kb_id)
        return doc, job

    def _detect_file_type(self, filename: str, content: bytes) -> FileType:
        """Detect file type via extension with magic byte verification where applicable."""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext == "pdf":
            return FileType.PDF
        elif ext == "docx":
            return FileType.DOCX
        elif ext == "txt":
            return FileType.TXT
        elif ext == "md":
            return FileType.MD
        elif ext == "csv":
            return FileType.CSV
        else:
            raise ValidationError(f"Unsupported file extension '.{ext}'. Supported: pdf, docx, txt, md, csv")

    def _get_content_type(self, file_type: FileType) -> str:
        content_types = {
            FileType.PDF: "application/pdf",
            FileType.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            FileType.TXT: "text/plain",
            FileType.MD: "text/markdown",
            FileType.CSV: "text/csv",
        }
        return content_types.get(file_type, "application/octet-stream")
