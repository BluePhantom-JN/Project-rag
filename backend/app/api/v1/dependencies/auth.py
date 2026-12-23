"""
Authentication & authorization FastAPI dependencies — PHASE 3 COMPLETE.

FASTAPI DEPENDENCY INJECTION EXPLAINED
========================================
FastAPI resolves Depends() by calling the dependency function, caching its
result within the request scope, and injecting it into the handler.

Consider:
    async def route(ctx: TenantContext = Depends(get_tenant_context_from_header)):
        ...

FastAPI calls get_tenant_context_from_header(), which:
  1. Calls get_current_user() — extracts + decodes JWT
  2. Reads X-Organization-ID header
  3. Queries the memberships collection
  4. Returns TenantContext

If TWO handlers in the same request chain both Depend on get_current_user(),
FastAPI calls it only ONCE and reuses the result.  This is automatic memoization
within a request — no extra DB lookups for shared dependencies.

DEPENDENCY VARIANTS
====================
1. get_tenant_context_from_header  — for routes WITHOUT org_id in the URL path
   (e.g., GET /knowledge-bases uses X-Organization-ID header)

2. get_tenant_context_from_path    — for routes WITH {org_id} in the URL path
   (e.g., GET /organizations/{org_id} uses path parameter directly)

Both use the same underlying _resolve_tenant() function.

NEVER TRUST org_id FROM THE REQUEST BODY
==========================================
The TenantContext.org_id comes exclusively from:
  - The verified membership record in MongoDB (not the JWT, not the request)

A malicious user cannot gain access to org B by supplying org_id=B in a header
or body — the dependency verifies they have an ACTIVE membership in org B.
"""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import Depends, Header, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.constants import MembershipStatus, Permission, UserRole, has_permission
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import AccessTokenData, decode_access_token
from app.modules.authentication.repository import UserRepository
from app.modules.organizations.repository import MembershipRepository

logger = structlog.get_logger(__name__)

# HTTPBearer: Swagger "Authorize" accepts a pasted access token (login takes JSON,
# so the OAuth2 password form could not work).
bearer_scheme = HTTPBearer(auto_error=False)


# =============================================================================
# Step 1 — JWT Extraction & Verification
# =============================================================================

async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AccessTokenData:
    """
    Extract and verify the Bearer token.

    Raises UnauthorizedError if token is absent, malformed, or expired.
    Returns AccessTokenData (user_id, email, token_type).

    NOTE: We do NOT query the database here.  The JWT is self-verifying via
    its signature.  A database lookup to confirm the user still exists
    happens in _resolve_tenant() — not on every single request,
    only on the first request that needs org-scoped access.
    """
    token = credentials.credentials if credentials else None
    if not token:
        raise UnauthorizedError("Authorization header missing or malformed")
    return decode_access_token(token)


CurrentUser = Annotated[AccessTokenData, Depends(get_current_user)]


# =============================================================================
# Step 2 — Tenant Context
# =============================================================================

class TenantContext:
    """
    Fully resolved authorization context for a single request.

    Built from: JWT (user_id) → Membership record (org_id, role).
    Injected into service calls to enforce tenant isolation.
    """

    def __init__(
        self,
        user_id: str,
        org_id: str,
        role: UserRole,
        email: str,
    ) -> None:
        self.user_id = user_id
        self.org_id = org_id
        self.role = role
        self.email = email

    def has_permission(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)

    def require_permission(self, permission: Permission) -> None:
        """Raise ForbiddenError if the caller lacks *permission*."""
        if not self.has_permission(permission):
            raise ForbiddenError(
                f"Your role '{self.role}' does not have the required permission: '{permission}'"
            )

    def __repr__(self) -> str:
        return f"TenantContext(user={self.user_id!r}, org={self.org_id!r}, role={self.role!r})"


async def _resolve_tenant(user_id: str, org_id: str, email: str) -> TenantContext:
    """
    Core tenant resolution — verify user is an active member of org.

    This is the AUTHORIZATION CHECK that runs on every protected, org-scoped request.

    WHY check membership and not just trust the JWT?
    If a user is removed from an organization, their existing access tokens
    should immediately lose access to that org's data.  Since JWTs don't
    contain org membership, we must check the live membership record.
    """
    membership_repo = MembershipRepository()
    membership = await membership_repo.find_by_user_and_org(user_id, org_id)

    if not membership or membership.status != MembershipStatus.ACTIVE:
        raise ForbiddenError(
            f"You are not an active member of organization '{org_id}'"
        )

    structlog.contextvars.bind_contextvars(org_id=org_id, user_role=membership.role.value)
    return TenantContext(
        user_id=user_id,
        org_id=org_id,
        role=membership.role,
        email=email,
    )


async def get_tenant_context_from_header(
    current_user: CurrentUser,
    x_organization_id: Annotated[str | None, Header()] = None,
) -> TenantContext:
    """
    Resolve tenant context from the X-Organization-ID header.

    Use for routes that don't have org_id in the URL path:
      POST /knowledge-bases
      GET  /knowledge-bases
      POST /chat/conversations

    The client sends:
      X-Organization-ID: org_abc123
      Authorization: Bearer <access_token>
    """
    if not x_organization_id:
        raise ForbiddenError("X-Organization-ID header is required for this endpoint")
    return await _resolve_tenant(
        current_user.user_id, x_organization_id, current_user.email
    )


async def get_tenant_context_from_path(
    current_user: CurrentUser,
    organization_id: str = Path(...),
) -> TenantContext:
    """
    Resolve tenant context from the {organization_id} URL path parameter.

    Use for routes that include org_id in the URL:
      GET  /organizations/{organization_id}
      POST /organizations/{organization_id}/members
    """
    return await _resolve_tenant(
        current_user.user_id, organization_id, current_user.email
    )


# Annotated type aliases for clean route signatures
OrgContextHeader = Annotated[TenantContext, Depends(get_tenant_context_from_header)]
OrgContextPath = Annotated[TenantContext, Depends(get_tenant_context_from_path)]


# =============================================================================
# Step 3 — Permission gate factories
# =============================================================================

def require_permission(permission: Permission):
    """
    Dependency factory that enforces a specific permission.

    Returns the TenantContext so handlers can still access org_id/user_id.

    Usage (header-based org context):
        @router.post("/knowledge-bases")
        async def create_kb(
            ctx: Annotated[TenantContext, Depends(
                require_permission(Permission.CREATE_KNOWLEDGE_BASE)
            )],
        ):
            ...
    """
    async def _check(
        ctx: TenantContext = Depends(get_tenant_context_from_header),
    ) -> TenantContext:
        ctx.require_permission(permission)
        return ctx
    return _check


def require_permission_path(permission: Permission):
    """Same as require_permission but resolves org_id from path parameter."""
    async def _check(
        ctx: TenantContext = Depends(get_tenant_context_from_path),
    ) -> TenantContext:
        ctx.require_permission(permission)
        return ctx
    return _check


# =============================================================================
# Service dependency factories
# =============================================================================

def get_auth_service():
    """Provide a fully-wired AuthService for Depends()."""
    from app.modules.audit.repository import AuditRepository
    from app.modules.audit.service import AuditService
    from app.modules.authentication.repository import RefreshTokenRepository, UserRepository
    from app.modules.authentication.service import AuthService

    return AuthService(
        user_repo=UserRepository(),
        token_repo=RefreshTokenRepository(),
        audit=AuditService(AuditRepository()),
    )


def get_org_service():
    """Provide a fully-wired OrgService for Depends()."""
    from app.modules.audit.repository import AuditRepository
    from app.modules.audit.service import AuditService
    from app.modules.authentication.repository import UserRepository
    from app.modules.organizations.repository import MembershipRepository, OrganizationRepository
    from app.modules.organizations.service import OrgService

    return OrgService(
        org_repo=OrganizationRepository(),
        membership_repo=MembershipRepository(),
        user_repo=UserRepository(),
        audit=AuditService(AuditRepository()),
    )
