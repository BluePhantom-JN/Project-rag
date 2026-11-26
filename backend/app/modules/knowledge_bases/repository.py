"""
Data access repository for Knowledge Bases stored in MongoDB.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pymongo import ASCENDING

from app.infrastructure.mongodb.base_repository import BaseRepository
from app.shared.models.knowledge_base import ChunkingConfig, KnowledgeBase, RetrievalConfig
from app.shared.utilities.ids import generate_id


class KBRepository(BaseRepository[KnowledgeBase]):
    """Repository for 'knowledge_bases' collection."""

    def __init__(self) -> None:
        super().__init__("knowledge_bases", KnowledgeBase)

    async def create_kb(
        self,
        org_id: str,
        name: str,
        description: str,
        embedding_model: str,
        embedding_dimensions: int,
        chunking_config: ChunkingConfig,
        retrieval_config: RetrievalConfig,
    ) -> KnowledgeBase:
        kb_id = generate_id()
        now = datetime.now(UTC)
        doc = {
            "_id": kb_id,
            "org_id": org_id,
            "name": name,
            "description": description,
            "embedding_model": embedding_model,
            "embedding_dimensions": embedding_dimensions,
            "chunking_config": chunking_config.model_dump(),
            "retrieval_config": retrieval_config.model_dump(),
            "document_count": 0,
            "total_chunks": 0,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        await self.collection.insert_one(doc)
        return KnowledgeBase(
            id=kb_id,
            org_id=org_id,
            name=name,
            description=description,
            embedding_model=embedding_model,
            embedding_dimensions=embedding_dimensions,
            chunking_config=chunking_config,
            retrieval_config=retrieval_config,
            created_at=now,
            updated_at=now,
        )

    async def find_by_org(
        self, org_id: str, skip: int = 0, limit: int = 50
    ) -> list[KnowledgeBase]:
        return await self.find_many(
            {"org_id": org_id, "deleted_at": None},
            skip=skip,
            limit=limit,
            sort=[("created_at", ASCENDING)],
        )

    async def count_by_org(self, org_id: str) -> int:
        return await self.count({"org_id": org_id, "deleted_at": None})

    async def find_by_id_and_org(self, kb_id: str, org_id: str) -> KnowledgeBase | None:
        return await self.find_one({"_id": kb_id, "org_id": org_id, "deleted_at": None})

    async def update_kb(
        self,
        kb_id: str,
        org_id: str,
        name: str | None = None,
        description: str | None = None,
        chunking_config: ChunkingConfig | None = None,
        retrieval_config: RetrievalConfig | None = None,
    ) -> bool:
        updates: dict[str, object] = {"updated_at": datetime.now(UTC)}
        if name is not None:
            updates["name"] = name
        if description is not None:
            updates["description"] = description
        if chunking_config is not None:
            updates["chunking_config"] = chunking_config.model_dump()
        if retrieval_config is not None:
            updates["retrieval_config"] = retrieval_config.model_dump()

        result = await self.collection.update_one(
            {"_id": kb_id, "org_id": org_id, "deleted_at": None},
            {"$set": updates},
        )
        return result.modified_count > 0

    async def soft_delete(self, kb_id: str, org_id: str) -> bool:
        result = await self.collection.update_one(
            {"_id": kb_id, "org_id": org_id, "deleted_at": None},
            {"$set": {"deleted_at": datetime.now(UTC), "is_active": False}},
        )
        return result.matched_count > 0

    async def increment_stats(
        self, kb_id: str, org_id: str, documents_delta: int = 0, chunks_delta: int = 0
    ) -> None:
        inc: dict[str, int] = {}
        if documents_delta != 0:
            inc["document_count"] = documents_delta
        if chunks_delta != 0:
            inc["total_chunks"] = chunks_delta
        if inc:
            await self.collection.update_one(
                {"_id": kb_id, "org_id": org_id},
                {"$inc": inc, "$set": {"updated_at": datetime.now(UTC)}},
            )
