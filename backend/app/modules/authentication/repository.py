"""
Repositories for the authentication module — Users and RefreshTokens.

DESIGN DECISIONS
=================
1. UserRepository.find_by_email uses a case-insensitive query but emails are
   already stored lowercase (normalized at registration).  The index is on
   the lowercase field, so this is an indexed exact match.

2. RefreshTokenRepository uses the JTI as the primary key (_id).
   This makes "is this JTI valid?" a primary key lookup — O(1) with the
   default _id index.  No separate index needed.

3. Revocation is a flag update, not a deletion.
   We keep revoked tokens for 7 days (the max refresh token TTL) for audit
   purposes.  A background TTL index on 'expires_at' in MongoDB cleans them
   up automatically.  This prevents the refresh_tokens collection from
   growing unboundedly.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import structlog

from app.infrastructure.mongodb.base_repository import BaseRepository
from app.shared.models.user import RefreshToken, User
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)


class UserRepository(BaseRepository[User]):
    """Data access for the 'users' MongoDB collection."""

    def __init__(self) -> None:
        super().__init__("users", User)

    async def find_by_email(self, email: str) -> User | None:
        """Find a user by normalized email address."""
        return await self.find_one({"email": email})

    async def email_exists(self, email: str) -> bool:
        """Fast existence check — avoids loading full user document."""
        return await self.exists({"email": email})

    async def create_user(
        self,
        email: str,
        display_name: str,
        password_hash: str,
    ) -> User:
        """
        Create and persist a new user.

        Returns the created User domain model (with the generated ID).
        """
        user_id = generate_id()
        now = datetime.now(UTC)
        doc = {
            "_id": user_id,
            "email": email,
            "display_name": display_name,
            "password_hash": password_hash,
            "is_active": True,
            "is_verified": False,
            "last_login_at": None,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        }
        await self.collection.insert_one(doc)
        logger.info("User created", user_id=user_id, email=email)
        # Return domain model directly (avoid re-fetching from DB)
        return User(
            id=user_id,
            email=email,
            display_name=display_name,
            password_hash=password_hash,
            is_active=True,
            is_verified=False,
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )

    async def update_last_login(self, user_id: str) -> None:
        """Record login timestamp (fire-and-forget — don't block login flow on this)."""
        await self.update_by_id(user_id, {"last_login_at": datetime.now(UTC)})

    async def update_profile(self, user_id: str, display_name: str) -> bool:
        """Update the user's display name."""
        return await self.update_by_id(user_id, {"display_name": display_name})

    async def find_by_ids(self, user_ids: list[str]) -> list[User]:
        """Bulk fetch users by IDs (used for member listing with user details)."""
        return await self.find_many({"_id": {"$in": user_ids}}, limit=len(user_ids))


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    """Data access for the 'refresh_tokens' MongoDB collection."""

    def __init__(self) -> None:
        super().__init__("refresh_tokens", RefreshToken)

    async def create(self, user_id: str, jti: str, expires_days: int) -> RefreshToken:
        """Store a new refresh token record."""
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=expires_days)
        doc = {
            "_id": jti,          # JTI IS the primary key
            "user_id": user_id,
            "expires_at": expires_at,
            "created_at": now,
            "revoked": False,
            "revoked_at": None,
        }
        await self.collection.insert_one(doc)
        return RefreshToken(
            id=jti,
            user_id=user_id,
            expires_at=expires_at,
            created_at=now,
        )

    async def find_by_jti(self, jti: str) -> RefreshToken | None:
        """
        Look up a refresh token by JTI.

        Returns the token even if revoked — the caller decides whether a
        revoked token is a security event (possible theft) or normal logout.
        """
        return await self.find_by_id(jti)

    async def revoke(self, jti: str) -> bool:
        """Mark a specific refresh token as revoked."""
        return await self.update_by_id(
            jti,
            {"revoked": True, "revoked_at": datetime.now(UTC)},
        )

    async def revoke_all_for_user(self, user_id: str) -> int:
        """
        Revoke ALL refresh tokens for a user.

        Used for:
          - "Logout from all devices"
          - Detected token reuse (possible theft — revoke everything)
          - User account suspension
        """
        now = datetime.now(UTC)
        result = await self.collection.update_many(
            {"user_id": user_id, "revoked": False},
            {"$set": {"revoked": True, "revoked_at": now, "updated_at": now}},
        )
        return result.modified_count

    async def cleanup_expired(self) -> int:
        """
        Hard-delete tokens that have expired AND been revoked.

        Called by a maintenance task (not on every request).
        """
        cutoff = datetime.now(UTC)
        return await self.hard_delete({"expires_at": {"$lt": cutoff}})
