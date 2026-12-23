"""
Business logic service for Document management.
"""

from __future__ import annotations

import structlog

from app.core.constants import AuditAction, DocumentStatus
from app.core.exceptions import NotFoundError
from app.modules.audit.service import AuditService
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.shared.models.document import Document, IngestionJob

logger = structlog.get_logger(__name__)


class DocumentService:
    """Service managing Document metadata, status, and lifecycle."""

    def __init__(
        self,
        doc_repo: DocumentRepository,
        chunk_repo: ChunkRepository,
        job_repo: IngestionJobRepository,
        audit: AuditService,
    ) -> None:
        self._docs = doc_repo
        self._chunks = chunk_repo
        self._jobs = job_repo
        self._audit = audit

    async def get_document(self, doc_id: str, org_id: str) -> Document:
        doc = await self._docs.find_by_id_and_org(doc_id, org_id)
        if not doc:
            raise NotFoundError(f"Document '{doc_id}' in org '{org_id}'")
        return doc

    async def list_documents(
        self, kb_id: str | None, org_id: str, skip: int = 0, limit: int = 50
    ) -> tuple[list[Document], int]:
        docs = await self._docs.find_by_kb(kb_id, org_id, skip=skip, limit=limit)
        total = await self._docs.count_by_kb(kb_id, org_id)
        return docs, total

    async def get_latest_job(self, doc_id: str, org_id: str) -> IngestionJob | None:
        return await self._jobs.find_latest_by_doc(doc_id, org_id)

    async def delete_document(
        self, doc_id: str, org_id: str, user_id: str, ip_address: str | None = None
    ) -> None:
        doc = await self.get_document(doc_id, org_id)
        await self._docs.soft_delete(doc_id, org_id)
        await self._chunks.delete_by_document(doc_id, org_id)

        await self._audit.log(
            AuditAction.DOCUMENT_DELETE,
            resource_type="document",
            org_id=org_id,
            user_id=user_id,
            resource_id=doc_id,
            details={"filename": doc.filename},
            ip_address=ip_address,
        )
        logger.info("Document deleted", doc_id=doc_id, org_id=org_id)
