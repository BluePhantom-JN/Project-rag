"""
User domain model — internal representation of a user record.

DESIGN: Domain Model vs. API Schema
=====================================
The domain model is the application's internal representation of an entity.
It may contain sensitive fields (password_hash) that are NEVER sent to clients.

The API schema (UserOut in schemas/auth.py) is the public representation —
it explicitly excludes sensitive fields and may reshape data for the wire.

This separation means:
  - Service layer works with rich domain models
  - Route layer converts domain → API schema before returning
  - There is no path by which password_hash can accidentally leak

NEVER construct a UserOut from a dict that includes password_hash by using
model_dump(exclude={"password_hash"}) — that approach is fragile (typos,
new fields added).  Instead, build UserOut explicitly from selected fields.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr


class User(BaseModel):
    """
    Internal user domain model.

    Fields map 1:1 to the MongoDB 'users' collection schema.
    The 'id' field maps to MongoDB's '_id' field (handled by BaseRepository).
    """

    id: str
    email: str            # Always lowercase (normalized at registration)
    display_name: str
    password_hash: str    # bcrypt hash — NEVER expose in API responses
    is_active: bool = True
    is_verified: bool = False    # Phase 12: email verification
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    def to_public_dict(self) -> dict:
        """
        Return a dict safe to pass to UserOut.

        Explicitly excludes password_hash and any other sensitive fields.
        """
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "is_active": self.is_active,
            "is_verified": self.is_verified,
            "last_login_at": self.last_login_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class RefreshToken(BaseModel):
    """
    Stored refresh token record.

    WHY store refresh tokens in the database?
    ==========================================
    Stateless JWTs cannot be revoked before expiry.  If a user clicks
    "Logout" and we only delete the browser cookie, the refresh token
    is still valid on the server and could be reused if stolen.

    By storing a record for each issued refresh token (keyed by JTI),
    we can:
      - Single logout: revoke one specific JTI
      - Logout everywhere: revoke all JTIs for a user
      - Detect token reuse: if a revoked JTI is presented, it may indicate
        token theft — log it and revoke ALL tokens for that user

    The 'id' field IS the JTI — primary key lookup is O(1).
    """

    id: str              # = JTI (JWT ID claim)
    user_id: str
    expires_at: datetime
    created_at: datetime
    revoked: bool = False
    revoked_at: datetime | None = None

    @property
    def is_expired(self) -> bool:
        from datetime import UTC
        from datetime import datetime as dt
        return dt.now(UTC) > self.expires_at.replace(tzinfo=UTC if self.expires_at.tzinfo is None else self.expires_at.tzinfo)

    @property
    def is_valid(self) -> bool:
        return not self.revoked and not self.is_expired
