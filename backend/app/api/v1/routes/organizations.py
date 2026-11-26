"""
Organization routes — /api/v1/organizations/*

ROUTE DESIGN RATIONALE
========================
Organization routes use path-based tenant context (org_id in URL) because:
  - The URL explicitly identifies the resource being operated on
  - REST convention: /organizations/{org_id} refers to that specific org
  - The dependency verifies membership before the route handler runs

For routes WITHOUT org_id in the path (like POST /organizations to create
a new org), we use CurrentUser only — the creator's user_id is enough.
Listing "my organizations" is scoped to the current user, not a specific org.
"""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Path, Query, status

from app.api.v1.dependencies.auth import (
    CurrentUser,
    OrgContextPath,
    get_org_service,
    require_permission_path,
)
from app.api.v1.schemas.common import ApiResponse, PaginatedResponse, PaginationMeta
from app.api.v1.schemas.organizations import (
    MemberInviteRequest,
    MemberOut,
    MemberRoleUpdateRequest,
    OrgCreateRequest,
    OrgOut,
    OrgSettingsOut,
    OrgUpdateRequest,
    OrgUsageOut,
)
from app.core.constants import Permission
from app.modules.organizations.service import OrgService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/organizations")


def _org_to_out(org) -> OrgOut:
    return OrgOut(
        id=org.id, name=org.name, slug=org.slug,
        plan=org.plan, status=org.status,
        settings=OrgSettingsOut(**org.settings.model_dump()),
        usage=OrgUsageOut(**org.usage.model_dump()),
        created_at=org.created_at, updated_at=org.updated_at,
    )


# =============================================================================
# POST /organizations — create a new org (any authenticated user)
# =============================================================================

@router.post(
    "",
    response_model=ApiResponse[OrgOut],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization",
)
async def create_organization(
    body: OrgCreateRequest,
    current_user: CurrentUser,
    org_svc: OrgService = Depends(get_org_service),
) -> ApiResponse[OrgOut]:
    """
    Create a new organization.  The creator automatically becomes org_admin.
    Any authenticated user can create an organization.
    """
    org = await org_svc.create_organization(
        name=body.name,
        creator_user_id=current_user.user_id,
    )
    return ApiResponse(data=_org_to_out(org))


# =============================================================================
# GET /organizations — list orgs the current user belongs to
# =============================================================================

@router.get(
    "",
    response_model=ApiResponse[list[OrgOut]],
    summary="List organizations the current user belongs to",
)
async def list_my_organizations(
    current_user: CurrentUser,
    org_svc: OrgService = Depends(get_org_service),
) -> ApiResponse[list[OrgOut]]:
    """Return all organizations where the current user has an active membership."""
    orgs = await org_svc.list_user_organizations(current_user.user_id)
    return ApiResponse(data=[_org_to_out(o) for o in orgs])


# =============================================================================
# GET /organizations/{organization_id}
# =============================================================================

@router.get(
    "/{organization_id}",
    response_model=ApiResponse[OrgOut],
    summary="Get organization details",
)
async def get_organization(
    ctx: Annotated[object, Depends(require_permission_path(Permission.VIEW_ORGANIZATION))],
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
) -> ApiResponse[OrgOut]:
    """Get details for a specific organization. Requires membership."""
    org = await org_svc.get_organization(organization_id)
    return ApiResponse(data=_org_to_out(org))


# =============================================================================
# PUT /organizations/{organization_id}
# =============================================================================

@router.put(
    "/{organization_id}",
    response_model=ApiResponse[OrgOut],
    summary="Update organization details",
)
async def update_organization(
    body: OrgUpdateRequest,
    ctx: OrgContextPath,
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
) -> ApiResponse[OrgOut]:
    """Update organization name. Requires org_admin or higher."""
    ctx.require_permission(Permission.MANAGE_ORGANIZATION)
    org = await org_svc.update_organization(
        org_id=organization_id,
        acting_user_id=ctx.user_id,
        name=body.name,
    )
    return ApiResponse(data=_org_to_out(org))


# =============================================================================
# GET /organizations/{organization_id}/members
# =============================================================================

@router.get(
    "/{organization_id}/members",
    response_model=PaginatedResponse[MemberOut],
    summary="List organization members",
)
async def list_members(
    ctx: OrgContextPath,
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[MemberOut]:
    """List all active members of the organization."""
    ctx.require_permission(Permission.VIEW_MEMBERS)
    skip = (page - 1) * page_size

    memberships, users = await org_svc.list_members(
        organization_id, skip=skip, limit=page_size
    )
    # Build user lookup for efficient join
    user_map = {u.id: u for u in users}

    member_outs = [
        MemberOut(
            id=m.id,
            user_id=m.user_id,
            org_id=m.org_id,
            role=m.role,
            status=m.status,
            created_at=m.created_at,
            user_email=user_map[m.user_id].email if m.user_id in user_map else None,
            user_display_name=user_map[m.user_id].display_name if m.user_id in user_map else None,
        )
        for m in memberships
    ]

    total = await org_svc.count_members(organization_id)

    return PaginatedResponse(
        data=member_outs,
        pagination=PaginationMeta.from_total(total=total, page=page, page_size=page_size),
    )


# =============================================================================
# POST /organizations/{organization_id}/members
# =============================================================================

@router.post(
    "/{organization_id}/members",
    response_model=ApiResponse[MemberOut],
    status_code=status.HTTP_201_CREATED,
    summary="Add a member to the organization",
)
async def add_member(
    body: MemberInviteRequest,
    ctx: OrgContextPath,
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
) -> ApiResponse[MemberOut]:
    """
    Add a registered user to the organization by email.
    The user must already have an EKIP account.
    """
    ctx.require_permission(Permission.MANAGE_MEMBERS)
    membership = await org_svc.add_member(
        org_id=organization_id,
        invitee_email=body.email,
        role=body.role,
        invited_by_user_id=ctx.user_id,
    )
    return ApiResponse(
        data=MemberOut(
            id=membership.id,
            user_id=membership.user_id,
            org_id=membership.org_id,
            role=membership.role,
            status=membership.status,
            created_at=membership.created_at,
        )
    )


# =============================================================================
# PUT /organizations/{organization_id}/members/{user_id}
# =============================================================================

@router.put(
    "/{organization_id}/members/{target_user_id}",
    response_model=ApiResponse[MemberOut],
    summary="Update a member's role",
)
async def update_member_role(
    body: MemberRoleUpdateRequest,
    ctx: OrgContextPath,
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
    target_user_id: str = Path(...),
) -> ApiResponse[MemberOut]:
    """Change a member's role within the organization."""
    ctx.require_permission(Permission.MANAGE_MEMBERS)
    membership = await org_svc.update_member_role(
        org_id=organization_id,
        target_user_id=target_user_id,
        new_role=body.role,
        acting_user_id=ctx.user_id,
    )
    return ApiResponse(
        data=MemberOut(
            id=membership.id,
            user_id=membership.user_id,
            org_id=membership.org_id,
            role=membership.role,
            status=membership.status,
            created_at=membership.created_at,
        )
    )


# =============================================================================
# DELETE /organizations/{organization_id}/members/{user_id}
# =============================================================================

@router.delete(
    "/{organization_id}/members/{target_user_id}",
    response_model=ApiResponse[None],
    summary="Remove a member from the organization",
)
async def remove_member(
    ctx: OrgContextPath,
    org_svc: OrgService = Depends(get_org_service),
    organization_id: str = Path(...),
    target_user_id: str = Path(...),
) -> ApiResponse[None]:
    """Remove a member from the organization. Cannot remove the owner."""
    ctx.require_permission(Permission.MANAGE_MEMBERS)
    await org_svc.remove_member(
        org_id=organization_id,
        target_user_id=target_user_id,
        acting_user_id=ctx.user_id,
    )
    return ApiResponse(data=None)
