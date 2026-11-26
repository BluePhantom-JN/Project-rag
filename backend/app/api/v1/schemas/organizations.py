"""
Pydantic schemas for Organization and Membership API endpoints.

WHY A SEPARATE SETTINGS SCHEMA?
=================================
OrgSettingsIn allows the client to update specific settings.
All fields are Optional so a PATCH-style update is possible without
sending the entire settings object.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.constants import MembershipStatus, OrganizationPlan, OrganizationStatus, UserRole


# =============================================================================
# Organization schemas
# =============================================================================

class OrgSettingsIn(BaseModel):
    """Partial update for organization settings."""
    max_knowledge_bases: int | None = Field(None, ge=1, le=100)
    max_documents_per_kb: int | None = Field(None, ge=1, le=50_000)
    max_file_size_mb: int | None = Field(None, ge=1, le=500)


class OrgSettingsOut(BaseModel):
    max_knowledge_bases: int
    max_documents_per_kb: int
    max_file_size_mb: int
    allowed_embedding_models: list[str]


class OrgUsageOut(BaseModel):
    total_documents: int
    total_queries: int
    total_tokens_used: int


class OrgCreateRequest(BaseModel):
    """Body for POST /organizations."""

    name: str = Field(..., min_length=3, max_length=100)
    description: str | None = Field(None, max_length=500)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        return v.strip()


class OrgUpdateRequest(BaseModel):
    """Body for PUT /organizations/{org_id}."""

    name: str | None = Field(None, min_length=3, max_length=100)
    settings: OrgSettingsIn | None = None


class OrgOut(BaseModel):
    """Public organization representation."""

    id: str
    name: str
    slug: str
    plan: OrganizationPlan
    status: OrganizationStatus
    settings: OrgSettingsOut
    usage: OrgUsageOut
    created_at: datetime
    updated_at: datetime


# =============================================================================
# Membership schemas
# =============================================================================

class MemberInviteRequest(BaseModel):
    """Body for POST /organizations/{org_id}/members."""

    email: str = Field(..., description="Email of the user to invite")
    role: UserRole = UserRole.VIEWER

    @field_validator("email", mode="before")
    @classmethod
    def _normalize(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("role")
    @classmethod
    def _not_super_admin(cls, v: UserRole) -> UserRole:
        """
        Org admins cannot grant super_admin through the membership invite.
        super_admin is a platform-level role assigned out-of-band.
        """
        if v == UserRole.SUPER_ADMIN:
            raise ValueError("Cannot assign super_admin role via invite")
        return v


class MemberRoleUpdateRequest(BaseModel):
    """Body for PUT /organizations/{org_id}/members/{user_id}."""

    role: UserRole

    @field_validator("role")
    @classmethod
    def _not_super_admin(cls, v: UserRole) -> UserRole:
        if v == UserRole.SUPER_ADMIN:
            raise ValueError("Cannot assign super_admin role via this endpoint")
        return v


class MemberOut(BaseModel):
    """Public membership representation with optional nested user info."""

    id: str
    user_id: str
    org_id: str
    role: UserRole
    status: MembershipStatus
    created_at: datetime
    # Optionally populated by the service
    user_email: str | None = None
    user_display_name: str | None = None
