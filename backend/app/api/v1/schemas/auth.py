"""
Pydantic schemas for authentication API endpoints.

SCHEMA SEPARATION PRINCIPLE
=============================
Request schemas (In)  — validate what the CLIENT sends to us
Response schemas (Out) — define what WE send to the CLIENT

This two-schema pattern ensures:
  1. We never accidentally expose a field the client sent (like a hypothetical
     is_admin: true in the request body — we ignore it, we don't reflect it)
  2. We never accidentally include internal fields (password_hash) in responses
  3. Validation rules (min_length, pattern) are co-located with the schema

Pydantic v2 validators run before the model is constructed, so a 7-character
password never reaches the service layer — it's rejected at the boundary.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


# =============================================================================
# Request schemas (CLIENT → SERVER)
# =============================================================================

class RegisterRequest(BaseModel):
    """Body for POST /auth/register."""

    email: EmailStr = Field(..., description="Valid email address (normalized to lowercase)")
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Minimum 8 characters",
    )
    display_name: str = Field(..., min_length=2, max_length=100)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip_display_name(cls, v: str) -> str:
        return v.strip()


class LoginRequest(BaseModel):
    """Body for POST /auth/login."""

    email: EmailStr
    password: str = Field(..., min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class RefreshRequest(BaseModel):
    """Body for POST /auth/refresh."""

    refresh_token: str = Field(..., min_length=10)


class LogoutRequest(BaseModel):
    """Body for POST /auth/logout."""

    refresh_token: str = Field(..., min_length=10)


class UpdateProfileRequest(BaseModel):
    """Body for PUT /auth/me — all fields optional (partial update)."""

    display_name: str | None = Field(None, min_length=2, max_length=100)

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v else v


# =============================================================================
# Response schemas (SERVER → CLIENT)
# =============================================================================

class UserOut(BaseModel):
    """
    Public user representation.

    DOES NOT include: password_hash, internal flags, audit fields.
    Built explicitly from User.to_public_dict() — not via model_dump()
    with exclude, which is fragile.
    """

    id: str
    email: str
    display_name: str
    is_active: bool
    is_verified: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    """Response for login and refresh endpoints."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int           # Access token lifetime in seconds
    user: UserOut


class RegisterResponse(BaseModel):
    """Response for registration — no tokens yet (email verification in Phase 12)."""

    user: UserOut
    message: str = "Registration successful. You can now log in."
