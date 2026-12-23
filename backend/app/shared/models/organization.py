"""
Organization and Membership domain models.

MULTI-TENANCY MODEL
====================
Every piece of data in EKIP is scoped to an Organization.  The Organization
is the tenant.  Users belong to organizations through Membership records.

One user can belong to MULTIPLE organizations with DIFFERENT roles in each.
This is a many-to-many relationship:
  User ←→ Membership ←→ Organization

The Membership record is the join table that holds:
  - Which user
  - Which organization
  - What role they have in that org
  - Whether they're active

TENANT ISOLATION
=================
The 'org_id' on every data entity (documents, KBs, conversations, etc.)
is derived from the authenticated user's Membership record — never from the
request body.  A malicious user cannot supply a different org_id to access
another org's data because:
  1. The JWT contains only user_id (not org_id)
  2. The TenantContext dependency looks up the org_id from the Membership record
  3. The repo layer appends org_id to every query as a mandatory filter
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.core.constants import (
    MembershipStatus,
    OrganizationPlan,
    OrganizationStatus,
    UserRole,
)


class OrgSettings(BaseModel):
    """Configurable limits and allowed resources for an organization."""

    max_knowledge_bases: int = 10
    max_documents_per_kb: int = 1_000
    max_file_size_mb: int = 50
    allowed_embedding_models: list[str] = ["gemini-embedding-001"]


class OrgUsage(BaseModel):
    """Running totals of resource consumption (updated asynchronously)."""

    total_documents: int = 0
    total_queries: int = 0
    total_tokens_used: int = 0


class Organization(BaseModel):
    """
    Internal organization domain model.

    'id' maps to MongoDB '_id' (UUID string).
    'slug' is a human-readable, URL-safe identifier derived from 'name'.
    'owner_user_id' is the original creator — always has org_admin role
    regardless of their Membership.role (which can be changed).
    """

    id: str
    name: str
    slug: str
    owner_user_id: str
    plan: OrganizationPlan = OrganizationPlan.FREE
    status: OrganizationStatus = OrganizationStatus.ACTIVE
    settings: OrgSettings = OrgSettings()
    usage: OrgUsage = OrgUsage()
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None

    model_config = {"from_attributes": True}


class Membership(BaseModel):
    """
    Relationship between a User and an Organization, with a role.

    One user can have one membership per organization (enforced by unique index).
    Roles control permissions within that organization (see constants.ROLE_PERMISSIONS).
    """

    id: str
    user_id: str
    org_id: str
    role: UserRole
    invited_by_user_id: str | None = None
    status: MembershipStatus = MembershipStatus.ACTIVE
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
