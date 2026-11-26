"""
Repositories for Organization and Membership data access.

TENANT SCOPING AT THE REPOSITORY BOUNDARY
==========================================
The organization repository methods that return org-scoped data always
require org_id as a parameter.  This is an explicit, deliberate design:

  WRONG (implicit scoping — easy to forget):
    async def list_kbs(self) -> list[KnowledgeBase]: ...  # forgot org filter

  RIGHT (explicit scoping — compiler error if you forget to pass org_id):
    async def list_kbs(self, org_id: str) -> list[KnowledgeBase]: ...

By making org_id a required parameter (not an optional filter), the Python
type system enforces tenant isolation at the repository level.  You literally
cannot call list_kbs() without providing an org_id.

UNIQUE SLUG GENERATION
=======================
Slug uniqueness is enforced at the application level (not by MongoDB unique
index) because we need to generate a unique slug BEFORE inserting.  The
pattern:
  1. Generate base_slug from org name
  2. Check if it exists
  3. If yes, append -2, -3, ... until unique
  4. Insert with final slug

This is a "check-then-act" race condition under high concurrency, but:
  - Org creation is rare (not a hot path)
  - Even if two orgs get the same slug, MongoDB's unique index on 'slug'
    will catch it and we retry with the next counter value
  - We document this and handle the DuplicateKeyError in the service
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from app.core.constants import MembershipStatus, OrganizationPlan, OrganizationStatus, UserRole
from app.infrastructure.mongodb.base_repository import BaseRepository
from app.shared.models.organization import Membership, OrgSettings, OrgUsage, Organization
from app.shared.utilities.ids import generate_id
from app.shared.utilities.text import slugify

logger = structlog.get_logger(__name__)


class OrganizationRepository(BaseRepository[Organization]):
    """Data access for the 'knowledge_bases' (wait — 'organizations') collection."""

    def __init__(self) -> None:
        super().__init__("organizations", Organization)

    async def _generate_unique_slug(self, base_slug: str) -> str:
        """Return a slug that does not yet exist in the collection."""
        slug = base_slug
        counter = 2
        while await self.exists({"slug": slug}):
            slug = f"{base_slug}-{counter}"
            counter += 1
            if counter > 100:
                # Safety valve — append random suffix if name space exhausted
                from app.shared.utilities.ids import generate_id
                slug = f"{base_slug}-{generate_id()[:8]}"
                break
        return slug

    async def create_organization(
        self,
        name: str,
        owner_user_id: str,
        plan: OrganizationPlan = OrganizationPlan.FREE,
    ) -> Organization:
        """Create a new organization and return the domain model."""
        org_id = generate_id()
        now = datetime.now(UTC)
        base_slug = slugify(name)
        slug = await self._generate_unique_slug(base_slug)

        defaults = OrgSettings()
        usage = OrgUsage()

        doc = {
            "_id": org_id,
            "name": name,
            "slug": slug,
            "owner_user_id": owner_user_id,
            "plan": plan.value,
            "status": OrganizationStatus.ACTIVE.value,
            "settings": defaults.model_dump(),
            "usage": usage.model_dump(),
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        await self.collection.insert_one(doc)
        logger.info("Organization created", org_id=org_id, name=name, slug=slug)
        return Organization(
            id=org_id, name=name, slug=slug,
            owner_user_id=owner_user_id, plan=plan,
            status=OrganizationStatus.ACTIVE,
            settings=defaults, usage=usage,
            created_at=now, updated_at=now,
        )

    async def find_active_by_id(self, org_id: str) -> Organization | None:
        """Find an organization that is not soft-deleted."""
        return await self.find_one({"_id": org_id, "deleted_at": None})

    async def find_by_ids(self, org_ids: list[str]) -> list[Organization]:
        """Bulk fetch organizations by IDs."""
        return await self.find_many(
            {"_id": {"$in": org_ids}, "deleted_at": None},
            limit=len(org_ids),
        )

    async def update_name(self, org_id: str, name: str) -> bool:
        """Update the org name (slug is not changed to preserve existing links)."""
        return await self.update_by_id(org_id, {"name": name})

    async def increment_usage(self, org_id: str, field: str, amount: int = 1) -> None:
        """Atomically increment a usage counter (documents, queries, tokens)."""
        await self.collection.update_one(
            {"_id": org_id},
            {"$inc": {f"usage.{field}": amount}},
        )


class MembershipRepository(BaseRepository[Membership]):
    """Data access for the 'memberships' collection."""

    def __init__(self) -> None:
        super().__init__("memberships", Membership)

    async def create_membership(
        self,
        user_id: str,
        org_id: str,
        role: UserRole,
        invited_by_user_id: str | None = None,
    ) -> Membership:
        """Create a new membership record."""
        membership_id = generate_id()
        now = datetime.now(UTC)
        doc = {
            "_id": membership_id,
            "user_id": user_id,
            "org_id": org_id,
            "role": role.value,
            "invited_by_user_id": invited_by_user_id,
            "status": MembershipStatus.ACTIVE.value,
            "created_at": now,
            "updated_at": now,
        }
        await self.collection.insert_one(doc)
        return Membership(
            id=membership_id, user_id=user_id, org_id=org_id,
            role=role, invited_by_user_id=invited_by_user_id,
            status=MembershipStatus.ACTIVE,
            created_at=now, updated_at=now,
        )

    async def find_by_user_and_org(
        self, user_id: str, org_id: str
    ) -> Membership | None:
        """The core tenant-resolution query — called on every protected request."""
        return await self.find_one({
            "user_id": user_id,
            "org_id": org_id,
            "status": MembershipStatus.ACTIVE.value,
        })

    async def find_by_org(
        self,
        org_id: str,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Membership]:
        """List all active members of an organization."""
        return await self.find_many(
            {"org_id": org_id, "status": MembershipStatus.ACTIVE.value},
            skip=skip,
            limit=limit,
            sort=[("created_at", ASCENDING)],
        )

    async def count_by_org(self, org_id: str) -> int:
        return await self.count({"org_id": org_id, "status": MembershipStatus.ACTIVE.value})

    async def find_orgs_for_user(self, user_id: str) -> list[str]:
        """Return list of org_ids the user belongs to (active memberships only)."""
        docs = await self.collection.find(
            {"user_id": user_id, "status": MembershipStatus.ACTIVE.value},
            projection={"org_id": 1},
        ).to_list(length=100)
        return [d["org_id"] for d in docs]

    async def update_role(self, membership_id: str, role: UserRole) -> bool:
        return await self.update_by_id(membership_id, {"role": role.value})

    async def remove_member(self, user_id: str, org_id: str) -> bool:
        """Soft-remove by setting status to REMOVED."""
        result = await self.collection.update_one(
            {"user_id": user_id, "org_id": org_id},
            {"$set": {"status": MembershipStatus.REMOVED.value, "updated_at": datetime.now(UTC)}},
        )
        return result.matched_count > 0

    async def membership_exists(self, user_id: str, org_id: str) -> bool:
        return await self.exists({"user_id": user_id, "org_id": org_id, "status": MembershipStatus.ACTIVE.value})
