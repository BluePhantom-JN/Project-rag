"""
Governance Service managing retention enforcement and data lifecycle purging.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Dict, Optional
import structlog

from app.modules.audit.models import AuditAction
from app.modules.audit.service import AuditService
from app.modules.documents.repository import ChunkRepository, DocumentRepository
from app.modules.governance.models import PurgeResult, RetentionPolicy
from app.modules.governance.repository import GovernanceRepository
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)


class GovernanceService:
    """Orchestrates policy lifecycle, soft-deletion audits, and permanent data purging."""

    def __init__(
        self,
        gov_repo: Optional[GovernanceRepository] = None,
        doc_repo: Optional[DocumentRepository] = None,
        chunk_repo: Optional[ChunkRepository] = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        self.gov_repo = gov_repo or GovernanceRepository()
        self.doc_repo = doc_repo or DocumentRepository()
        self.chunk_repo = chunk_repo or ChunkRepository()
        self.audit_service = audit_service or AuditService()

    async def get_policy(self, org_id: str) -> RetentionPolicy:
        """Get or initialize default policy for organization."""
        policy = await self.gov_repo.get_by_org(org_id)
        if not policy:
            policy = RetentionPolicy(id=generate_id(), org_id=org_id)
            await self.gov_repo.upsert_policy(policy)
        return policy

    async def update_policy(self, org_id: str, updates: Dict[str, Any]) -> RetentionPolicy:
        """Update tenant governance policy and log audit record."""
        current = await self.get_policy(org_id)
        data = current.model_dump()
        for k, v in updates.items():
            if k in data and k not in ("id", "org_id", "created_at"):
                data[k] = v

        updated_policy = RetentionPolicy(**data)
        saved = await self.gov_repo.upsert_policy(updated_policy)

        await self.audit_service.record_event(
            org_id=org_id,
            action=AuditAction.GOVERNANCE_UPDATE,
            resource_type="retention_policy",
            resource_id=saved.id,
            details={"updated_fields": list(updates.keys())}
        )

        return saved

    async def execute_retention_purge(self, org_id: str, user_id: Optional[str] = None) -> PurgeResult:
        """
        Permanently remove soft-deleted documents whose deletion timestamp exceeds
        the soft_delete_retention_days threshold.
        """
        policy = await self.get_policy(org_id)
        cutoff_date = datetime.now(UTC) - timedelta(days=policy.soft_delete_retention_days)

        # Find soft-deleted documents past retention window
        cursor = self.doc_repo.collection.find({
            "org_id": org_id,
            "deleted_at": {"$ne": None, "$lte": cutoff_date}
        })
        expired_docs = await cursor.to_list(length=100)

        purged_docs = 0
        purged_chunks = 0
        freed_bytes = 0
        details = []

        for doc in expired_docs:
            doc_id = doc.get("_id") or doc.get("id")
            file_size = doc.get("file_size_bytes", 0)

            # 1. Delete associated vector chunks
            chunk_res = await self.chunk_repo.collection.delete_many({
                "doc_id": doc_id,
                "org_id": org_id
            })
            del_chunks = chunk_res.deleted_count
            purged_chunks += del_chunks

            # 2. Delete document record
            await self.doc_repo.collection.delete_one({"_id": doc_id, "org_id": org_id})
            purged_docs += 1
            freed_bytes += file_size
            details.append(f"Purged document {doc_id} ({del_chunks} chunks)")

        result = PurgeResult(
            purged_documents_count=purged_docs,
            purged_chunks_count=purged_chunks,
            space_freed_bytes=freed_bytes,
            details=details
        )

        if purged_docs > 0:
            await self.audit_service.record_event(
                org_id=org_id,
                user_id=user_id,
                action=AuditAction.RETENTION_PURGE,
                resource_type="document_retention",
                details={
                    "purged_documents": purged_docs,
                    "purged_chunks": purged_chunks,
                    "space_freed_bytes": freed_bytes
                }
            )

        return result
