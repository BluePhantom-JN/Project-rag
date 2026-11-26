"""
FastAPI dependency injection providers for Knowledge Base, Document, and Ingestion services.
"""

from __future__ import annotations

from app.infrastructure.kafka.producer import get_kafka_producer
from app.infrastructure.object_storage.minio_provider import get_storage_provider
from app.modules.audit.repository import AuditRepository
from app.modules.audit.service import AuditService
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.modules.documents.service import DocumentService
from app.modules.ingestion.service import IngestionService
from app.modules.knowledge_bases.repository import KBRepository
from app.modules.knowledge_bases.service import KBService


def get_kb_service() -> KBService:
    return KBService(
        kb_repo=KBRepository(),
        audit=AuditService(AuditRepository()),
    )


def get_document_service() -> DocumentService:
    return DocumentService(
        doc_repo=DocumentRepository(),
        chunk_repo=ChunkRepository(),
        job_repo=IngestionJobRepository(),
        audit=AuditService(AuditRepository()),
    )


def get_ingestion_service() -> IngestionService:
    return IngestionService(
        doc_repo=DocumentRepository(),
        job_repo=IngestionJobRepository(),
        kb_repo=KBRepository(),
        storage=get_storage_provider(),
        kafka=get_kafka_producer(),
        audit=AuditService(AuditRepository()),
    )
