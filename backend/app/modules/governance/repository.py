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
        return await self.find_one({"org_id": org_id})

    async def upsert_policy(self, policy: RetentionPolicy) -> RetentionPolicy:
        """Insert or update policy for an organization."""
        now = datetime.now(UTC)
        policy.updated_at = now
        await self.collection.update_one(
            {"org_id": policy.org_id},
            {"$set": policy.model_dump()},
            upsert=True
        )
        return policy
