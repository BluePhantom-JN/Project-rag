"""
MongoDB repository for Governance & Retention Policies.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Optional

from app.infrastructure.mongodb.base_repository import BaseRepository
from app.modules.governance.models import RetentionPolicy


class GovernanceRepository(BaseRepository[RetentionPolicy]):
    """Data access repository for governance policies."""

    def __init__(self) -> None:
        super().__init__("governance_policies", RetentionPolicy)

    async def get_by_org(self, org_id: str) -> Optional[RetentionPolicy]:
        """Fetch policy by tenant organization."""
        raw = await self.collection.find_one({"org_id": org_id})
        if not raw:
            return None
        # Policies store their own string "id"; Mongo's _id may be an ObjectId
        # on records written before this fix, so never map _id -> id here.
        raw.pop("_id", None)
        return RetentionPolicy.model_validate(raw)

    async def upsert_policy(self, policy: RetentionPolicy) -> RetentionPolicy:
        """Insert or update policy for an organization."""
        now = datetime.now(UTC)
        policy.updated_at = now
        await self.collection.update_one(
            {"org_id": policy.org_id},
            {"$set": policy.model_dump(), "$setOnInsert": {"_id": policy.id}},
            upsert=True
        )
        return policy
