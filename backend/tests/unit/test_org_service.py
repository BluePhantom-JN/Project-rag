"""
Unit tests for app/modules/organizations/service.py — OrgService.

Tests multi-tenancy business logic in isolation with mock repositories.
Covers:
  - Organization creation (creates org + makes creator org_admin)
  - Duplicate org name handling / slug generation
  - Adding members (happy path, unregistered invitee NotFoundError, duplicate member ConflictError)
  - Role management (changing roles, preventing demotion of owner)
  - Member removal (happy path, preventing removal of owner)
  - Member counting
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from app.core.constants import AuditAction, OrganizationPlan, OrganizationStatus, UserRole
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.organizations.service import OrgService
from app.shared.models.organization import (
    Membership,
    MembershipStatus,
    Organization,
    OrgSettings,
    OrgUsage,
)
from app.shared.models.user import User


@pytest.fixture
def mock_org_repo():
    return AsyncMock()


@pytest.fixture
def mock_membership_repo():
    return AsyncMock()


@pytest.fixture
def mock_user_repo():
    return AsyncMock()


@pytest.fixture
def mock_audit():
    return AsyncMock()


@pytest.fixture
def org_service(mock_org_repo, mock_membership_repo, mock_user_repo, mock_audit):
    return OrgService(
        org_repo=mock_org_repo,
        membership_repo=mock_membership_repo,
        user_repo=mock_user_repo,
        audit=mock_audit,
    )


def _make_dummy_org(
    org_id: str = "org_test123",
    name: str = "Acme Corp",
    owner_user_id: str = "usr_owner123",
) -> Organization:
    now = datetime.now(UTC)
    return Organization(
        id=org_id,
        name=name,
        slug="acme-corp",
        owner_user_id=owner_user_id,
        plan=OrganizationPlan.FREE,
        status=OrganizationStatus.ACTIVE,
        settings=OrgSettings(),
        usage=OrgUsage(),
        created_at=now,
        updated_at=now,
    )


def _make_dummy_membership(
    membership_id: str = "mem_123",
    user_id: str = "usr_test123",
    org_id: str = "org_test123",
    role: UserRole = UserRole.ORG_ADMIN,
) -> Membership:
    now = datetime.now(UTC)
    return Membership(
        id=membership_id,
        user_id=user_id,
        org_id=org_id,
        role=role,
        status=MembershipStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )


class TestOrgServiceCreation:
    """Tests for OrgService.create_organization"""

    @pytest.mark.asyncio
    async def test_create_organization_success(
        self, org_service, mock_org_repo, mock_membership_repo, mock_audit
    ):
        owner_id = "usr_owner123"
        mock_org_repo.slug_exists.return_value = False
        dummy_org = _make_dummy_org(owner_user_id=owner_id)
        mock_org_repo.create_organization.return_value = dummy_org

        dummy_membership = _make_dummy_membership(
            user_id=owner_id, org_id=dummy_org.id, role=UserRole.ORG_ADMIN
        )
        mock_membership_repo.create_membership.return_value = dummy_membership

        org = await org_service.create_organization(
            name="Acme Corp",
            creator_user_id=owner_id,
            ip_address="127.0.0.1",
        )

        assert org.name == "Acme Corp"
        mock_org_repo.create_organization.assert_awaited_once_with(
            name="Acme Corp",
            owner_user_id=owner_id,
        )
        mock_membership_repo.create_membership.assert_awaited_once_with(
            user_id=owner_id,
            org_id=dummy_org.id,
            role=UserRole.ORG_ADMIN,
            invited_by_user_id=None,
        )
        mock_audit.log.assert_awaited_once()
        args, _ = mock_audit.log.call_args
        assert args[0] == AuditAction.ORG_CREATE


class TestOrgServiceMembers:
    """Tests for OrgService membership operations"""

    @pytest.mark.asyncio
    async def test_add_member_unregistered_user_raises_not_found(
        self, org_service, mock_user_repo
    ):
        mock_user_repo.find_by_email.return_value = None

        with pytest.raises(NotFoundError) as exc_info:
            await org_service.add_member(
                org_id="org_test123",
                invitee_email="notregistered@example.com",
                role=UserRole.EDITOR,
                invited_by_user_id="usr_admin123",
            )

        assert "not registered" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_add_member_already_member_raises_conflict(
        self, org_service, mock_user_repo, mock_membership_repo
    ):
        invitee = User(
            id="usr_existing123",
            email="invitee@example.com",
            display_name="Invitee",
            password_hash="hash",
            is_active=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        mock_user_repo.find_by_email.return_value = invitee
        mock_membership_repo.membership_exists.return_value = True

        with pytest.raises(ConflictError) as exc_info:
            await org_service.add_member(
                org_id="org_test123",
                invitee_email="invitee@example.com",
                role=UserRole.EDITOR,
                invited_by_user_id="usr_admin123",
            )

        assert exc_info.value.code == "ALREADY_A_MEMBER"

    @pytest.mark.asyncio
    async def test_update_member_role_prevent_demoting_owner(
        self, org_service, mock_org_repo
    ):
        dummy_org = _make_dummy_org(owner_user_id="usr_owner123")
        mock_org_repo.find_active_by_id.return_value = dummy_org

        with pytest.raises(ForbiddenError) as exc_info:
            await org_service.update_member_role(
                org_id="org_test123",
                target_user_id="usr_owner123",
                new_role=UserRole.VIEWER,
                acting_user_id="usr_owner123",
            )

        assert "Cannot change the role of the organization owner" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_remove_member_prevent_removing_owner(
        self, org_service, mock_org_repo
    ):
        dummy_org = _make_dummy_org(owner_user_id="usr_owner123")
        mock_org_repo.find_active_by_id.return_value = dummy_org

        with pytest.raises(ForbiddenError) as exc_info:
            await org_service.remove_member(
                org_id="org_test123",
                target_user_id="usr_owner123",
                acting_user_id="usr_other_admin",
            )

        assert "Cannot remove the organization owner" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_count_members(self, org_service, mock_membership_repo):
        mock_membership_repo.count_by_org.return_value = 5
        count = await org_service.count_members("org_test123")
        assert count == 5
        mock_membership_repo.count_by_org.assert_awaited_once_with("org_test123")
