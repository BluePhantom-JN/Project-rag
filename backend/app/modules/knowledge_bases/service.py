"""
Business logic service for Knowledge Bases.
"""

from __future__ import annotations

import structlog

from app.core.constants import AuditAction, AuditOutcome
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.knowledge_bases.repository import KBRepository
from app.shared.models.knowledge_base import ChunkingConfig, KnowledgeBase, RetrievalConfig

logger = structlog.get_logger(__name__)


class KBService:
    """Service layer managing Knowledge Bases lifecycle."""

    def __init__(self, kb_repo: KBRepository, audit: AuditService) -> None:
        self._kbs = kb_repo
        self._audit = audit

    async def create_kb(
        self,
        org_id: str,
        user_id: str,
        name: str,
        description: str = "",
        embedding_model: str = "gemini-embedding-001",
        embedding_dimensions: int = 768,
        chunking_config: ChunkingConfig | None = None,
        retrieval_config: RetrievalConfig | None = None,
        ip_address: str | None = None,
    ) -> KnowledgeBase:
        kb = await self._kbs.create_kb(
            org_id=org_id,
            name=name.strip(),
            description=description.strip(),
            embedding_model=embedding_model,
            embedding_dimensions=embedding_dimensions,
            chunking_config=chunking_config or ChunkingConfig(),
            retrieval_config=retrieval_config or RetrievalConfig(),
        )

        await self._audit.log(
            AuditAction.KB_CREATE,
            resource_type="knowledge_base",
            org_id=org_id,
            user_id=user_id,
            resource_id=kb.id,
            details={"name": kb.name, "embedding_model": embedding_model},
            ip_address=ip_address,
        )

        logger.info("Knowledge base created", kb_id=kb.id, org_id=org_id)
        return kb

    async def get_kb(self, kb_id: str, org_id: str) -> KnowledgeBase:
        kb = await self._kbs.find_by_id_and_org(kb_id, org_id)
        if not kb:
            raise NotFoundError(f"KnowledgeBase '{kb_id}' in org '{org_id}'")
        return kb

    async def list_kbs(
        self, org_id: str, skip: int = 0, limit: int = 50
    ) -> tuple[list[KnowledgeBase], int]:
        kbs = await self._kbs.find_by_org(org_id, skip=skip, limit=limit)
        total = await self._kbs.count_by_org(org_id)
        return kbs, total

    async def update_kb(
        self,
        kb_id: str,
        org_id: str,
        user_id: str,
        name: str | None = None,
        description: str | None = None,
        chunking_config: ChunkingConfig | None = None,
        retrieval_config: RetrievalConfig | None = None,
        ip_address: str | None = None,
    ) -> KnowledgeBase:
        kb = await self.get_kb(kb_id, org_id)
        await self._kbs.update_kb(
            kb_id=kb_id,
            org_id=org_id,
            name=name.strip() if name else None,
            description=description.strip() if description else None,
            chunking_config=chunking_config,
            retrieval_config=retrieval_config,
        )

        await self._audit.log(
            AuditAction.KB_UPDATE,
            resource_type="knowledge_base",
            org_id=org_id,
            user_id=user_id,
            resource_id=kb_id,
            details={"updated_fields": [k for k, v in (("name", name), ("description", description)) if v]},
            ip_address=ip_address,
        )

        return await self.get_kb(kb_id, org_id)

    async def delete_kb(
        self, kb_id: str, org_id: str, user_id: str, ip_address: str | None = None
    ) -> None:
        kb = await self.get_kb(kb_id, org_id)
        await self._kbs.soft_delete(kb_id, org_id)

        await self._audit.log(
            AuditAction.KB_DELETE,
            resource_type="knowledge_base",
            org_id=org_id,
            user_id=user_id,
            resource_id=kb_id,
            ip_address=ip_address,
        )
        logger.info("Knowledge base deleted", kb_id=kb_id, org_id=org_id)
