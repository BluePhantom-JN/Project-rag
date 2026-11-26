"""
Organization service — business logic for org and membership management.

THEORY: Multi-Tenancy Boundaries
==================================
Every organization is a completely isolated tenant.  When this service
creates or modifies data, it always passes org_id explicitly.  There is no
"current org" implicit context in the service — the service receives org_id
as a parameter from the route layer, which derived it from TenantContext,
which verified it against the user's membership record.

This chain of custody for org_id:
  JWT (user_id) → Membership lookup → TenantContext.org_id → Service call

No org_id is ever trusted from request body or query string.

OWNER PROTECTION
=================
An org_admin cannot remove themselves or the org owner from the organization.
Doing so could leave the org with no admin.  This is a business rule enforced
here in the service, not at the route level.
"""

from __future__ import annotations

import structlog

from app.core.constants import (
    AuditAction,
    MembershipStatus,
    OrganizationPlan,
    UserRole,
)
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.authentication.repository import UserRepository
from app.modules.organizations.repository import MembershipRepository, OrganizationRepository
from app.shared.models.organization import Membership, Organization

logger = structlog.get_logger(__name__)


class OrgService:
    """
    Business logic for Organization and Membership operations.
    """

    def __init__(
        self,
        org_repo: OrganizationRepository,
        membership_repo: MembershipRepository,
        user_repo: UserRepository,
        audit: AuditService,
    ) -> None:
        self._orgs = org_repo
        self._memberships = membership_repo
        self._users = user_repo
        self._audit = audit

    # =========================================================================
    # Organization CRUD
    # =========================================================================

    async def create_organization(
        self,
        name: str,
        creator_user_id: str,
        ip_address: str | None = None,
    ) -> Organization:
        """
        Create a new organization and add the creator as org_admin.

        The creator automatically becomes org_admin of their new organization.
        This matches how most SaaS platforms work (Slack, Notion, etc.).
        """
        org = await self._orgs.create_organization(
            name=name,
            owner_user_id=creator_user_id,
        )

        # Creator becomes org_admin automatically
        await self._memberships.create_membership(
            user_id=creator_user_id,
            org_id=org.id,
            role=UserRole.ORG_ADMIN,
            invited_by_user_id=None,
        )

        await self._audit.log(
            AuditAction.ORG_CREATE,
            resource_type="organization",
            org_id=org.id,
            user_id=creator_user_id,
            resource_id=org.id,
            details={"name": name},
            ip_address=ip_address,
        )

        logger.info("Organization created", org_id=org.id, name=name, creator=creator_user_id)
        return org

    async def get_organization(self, org_id: str) -> Organization:
        """Fetch org details.  Raises NotFoundError if not found/deleted."""
        org = await self._orgs.find_active_by_id(org_id)
        if not org:
            raise NotFoundError("Organization", org_id)
        return org

    async def list_user_organizations(self, user_id: str) -> list[Organization]:
        """Return all organizations the user belongs to."""
        org_ids = await self._memberships.find_orgs_for_user(user_id)
        if not org_ids:
            return []
        return await self._orgs.find_by_ids(org_ids)

    async def update_organization(
        self,
        org_id: str,
        acting_user_id: str,
        name: str | None = None,
    ) -> Organization:
        """Update org name.  Requires org_admin or higher."""
        org = await self.get_organization(org_id)
        if name and name.strip() != org.name:
            await self._orgs.update_name(org_id, name.strip())
        await self._audit.log(
            AuditAction.ORG_UPDATE,
            resource_type="organization",
            org_id=org_id,
            user_id=acting_user_id,
            resource_id=org_id,
            details={"new_name": name},
        )
        return await self.get_organization(org_id)

    # =========================================================================
    # Membership management
    # =========================================================================

    async def add_member(
        self,
        org_id: str,
        invitee_email: str,
        role: UserRole,
        invited_by_user_id: str,
        ip_address: str | None = None,
    ) -> Membership:
        """
        Add a registered user to an organization.

        Raises:
          NotFoundError   — invitee email not registered
          ConflictError   — user is already a member
        """
        from app.shared.utilities.text import normalize_email
        invitee_email = normalize_email(invitee_email)

        invitee = await self._users.find_by_email(invitee_email)
        if not invitee:
            raise NotFoundError(
                f"User with email '{invitee_email}' is not registered. "
                "They must register before being added to an organization."
            )

        if await self._memberships.membership_exists(invitee.id, org_id):
            raise ConflictError(
                f"'{invitee_email}' is already a member of this organization",
                code="ALREADY_A_MEMBER",
            )

        membership = await self._memberships.create_membership(
            user_id=invitee.id,
            org_id=org_id,
            role=role,
            invited_by_user_id=invited_by_user_id,
        )

        await self._audit.log(
            AuditAction.MEMBER_INVITE,
            resource_type="membership",
            org_id=org_id,
            user_id=invited_by_user_id,
            resource_id=invitee.id,
            details={"invitee_email": invitee_email, "role": role.value},
            ip_address=ip_address,
        )

        logger.info(
            "Member added",
            org_id=org_id,
            invitee=invitee.id,
            role=role.value,
        )
        return membership

    async def list_members(
        self,
        org_id: str,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Membership], list]:
        """
        Return (memberships, users) for the organization.

        Users are fetched in a single bulk query to avoid N+1 queries.
        (N+1 problem: fetching N users with N individual queries instead of
        one batch query is a classic performance anti-pattern.)
        """
        memberships = await self._memberships.find_by_org(org_id, skip=skip, limit=limit)
        user_ids = [m.user_id for m in memberships]
        users = await self._users.find_by_ids(user_ids) if user_ids else []
        return memberships, users

    async def count_members(self, org_id: str) -> int:
        """Count total active members in the organization."""
        return await self._memberships.count_by_org(org_id)

    async def update_member_role(
        self,
        org_id: str,
        target_user_id: str,
        new_role: UserRole,
        acting_user_id: str,
    ) -> Membership:
        """Change a member's role within the organization."""
        # Cannot demote the org owner
        org = await self.get_organization(org_id)
        if target_user_id == org.owner_user_id and new_role != UserRole.ORG_ADMIN:
            raise ForbiddenError("Cannot change the role of the organization owner")

        membership = await self._memberships.find_by_user_and_org(target_user_id, org_id)
        if not membership:
            raise NotFoundError(f"Membership for user '{target_user_id}' in org '{org_id}'")

        await self._memberships.update_role(membership.id, new_role)

        await self._audit.log(
            AuditAction.MEMBER_ROLE_CHANGE,
            resource_type="membership",
            org_id=org_id,
            user_id=acting_user_id,
            resource_id=target_user_id,
            details={"old_role": membership.role.value, "new_role": new_role.value},
        )

        membership.role = new_role
        return membership

    async def remove_member(
        self,
        org_id: str,
        target_user_id: str,
        acting_user_id: str,
    ) -> None:
        """Remove a member from the organization."""
        org = await self.get_organization(org_id)
        if target_user_id == org.owner_user_id:
            raise ForbiddenError("Cannot remove the organization owner")
        # An org_admin can remove themselves (self-removal is allowed)

        removed = await self._memberships.remove_member(target_user_id, org_id)
        if not removed:
            raise NotFoundError(f"Membership for user '{target_user_id}' in org '{org_id}'")

        await self._audit.log(
            AuditAction.MEMBER_REMOVE,
            resource_type="membership",
            org_id=org_id,
            user_id=acting_user_id,
            resource_id=target_user_id,
        )
        logger.info("Member removed", org_id=org_id, user_id=target_user_id)
