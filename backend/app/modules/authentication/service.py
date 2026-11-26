"""
Authentication service — registration, login, token lifecycle.

THEORY: The Service Layer
==========================
The Service Layer sits between the API routes (HTTP concerns) and the
Repositories (database concerns).  It is the home of BUSINESS LOGIC.

What belongs in the service:
  ✅ Password hashing decisions
  ✅ Duplicate email detection → ConflictError
  ✅ Invalid credentials → UnauthorizedError
  ✅ Token pair creation
  ✅ Audit log writing
  ✅ Coordinating multiple repositories

What does NOT belong in the service:
  ❌ HTTP status codes (that's the route layer)
  ❌ MongoDB query syntax (that's the repository)
  ❌ JWT claim format (that's core/security.py)

BCRYPT IN AN ASYNC CONTEXT
===========================
bcrypt's hash and verify operations are CPU-bound — they deliberately slow
(work factor = 12 by default ≈ 100-300 ms per operation on modern hardware).
This slowness is the security feature: brute-force attacks become impractical.

BUT: Python's asyncio event loop runs on a single thread.  A CPU-bound operation
blocks the event loop, preventing ALL other concurrent requests from being served
while one user is logging in.

Solution: `asyncio.to_thread()` offloads the CPU-bound call to Python's
ThreadPoolExecutor, releasing the event loop for other coroutines.
The calling coroutine awaits completion asynchronously.

This is different from I/O-bound awaiting (Motor, Redis, httpx) where the
OS handles the wait.  Here we're explicitly running blocking code in a thread.

REFRESH TOKEN ROTATION
=======================
On every token refresh:
  1. Verify the refresh token signature (python-jose)
  2. Look up the JTI in the database (not revoked? not expired?)
  3. REVOKE the old JTI immediately
  4. Issue a new access token + new refresh token (new JTI)
  5. Store the new JTI

This is called "refresh token rotation".  Benefits:
  - A stolen refresh token can only be used ONCE — the legitimate user's
    next refresh will detect the revoked JTI and alert us
  - Token reuse detection: if a revoked JTI is presented, it means either
    the token was stolen OR the client sent the same token twice. We revoke
    all tokens for that user to force re-login (paranoid mode).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import structlog

from app.core.constants import AuditAction, AuditOutcome
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import (
    create_token_pair,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from app.modules.audit.service import AuditService
from app.modules.authentication.repository import RefreshTokenRepository, UserRepository
from app.shared.models.user import User
from app.shared.utilities.ids import generate_id
from app.shared.utilities.text import normalize_email

logger = structlog.get_logger(__name__)


class AuthService:
    """
    Business logic for user authentication and token lifecycle.

    Injected dependencies (all stateless — no connection state):
      user_repo:    Read/write users collection
      token_repo:   Read/write refresh_tokens collection
      audit:        Write audit_logs collection
    """

    def __init__(
        self,
        user_repo: UserRepository,
        token_repo: RefreshTokenRepository,
        audit: AuditService,
    ) -> None:
        self._users = user_repo
        self._tokens = token_repo
        self._audit = audit

    # =========================================================================
    # Registration
    # =========================================================================

    async def register(
        self,
        email: str,
        password: str,
        display_name: str,
        ip_address: str | None = None,
    ) -> User:
        """
        Register a new user.

        Steps:
          1. Normalize email
          2. Check for duplicate (ConflictError if taken)
          3. Hash password in a thread (CPU-bound — releases event loop)
          4. Create user in DB
          5. Write audit log (failure here does NOT roll back registration)

        Returns the created User domain model (with password_hash — service
        layer callers must use User.to_public_dict() before returning to routes).
        """
        email = normalize_email(email)

        if await self._users.email_exists(email):
            raise ConflictError(
                f"An account with email '{email}' already exists",
                code="EMAIL_ALREADY_REGISTERED",
            )

        # asyncio.to_thread runs blocking bcrypt in a thread pool
        # This is essential for async performance — bcrypt takes ~200ms
        password_hash = await asyncio.to_thread(hash_password, password)

        user = await self._users.create_user(
            email=email,
            display_name=display_name,
            password_hash=password_hash,
        )

        await self._audit.log(
            AuditAction.USER_REGISTER,
            resource_type="user",
            user_id=user.id,
            resource_id=user.id,
            details={"email": email},
            ip_address=ip_address,
        )

        logger.info("User registered", user_id=user.id, email=email)
        return user

    # =========================================================================
    # Login
    # =========================================================================

    async def login(
        self,
        email: str,
        password: str,
        ip_address: str | None = None,
    ) -> tuple[str, str, User]:
        """
        Authenticate a user and issue a token pair.

        Returns (access_token, refresh_token, User).

        SECURITY NOTE: We always call verify_password() even if the user is
        not found.  This prevents timing attacks where an attacker can
        distinguish "user not found" from "wrong password" based on response time.

        Without this mitigation:
          - "user not found" → ~0 ms (no bcrypt, early return)
          - "wrong password" → ~200 ms (bcrypt)
          An attacker can enumerate valid email addresses by measuring latency.
        """
        from app.core.config import get_settings
        settings = get_settings()

        email = normalize_email(email)
        user = await self._users.find_by_email(email)

        # Always run bcrypt — prevents timing-based email enumeration
        dummy_hash = "$2b$12$dummy_hash_for_timing_attack_mitigation_xxxxxxxxxxx"
        check_hash = user.password_hash if user else dummy_hash
        is_valid = await asyncio.to_thread(verify_password, password, check_hash)

        if not user or not is_valid:
            await self._audit.log(
                AuditAction.USER_LOGIN_FAILED,
                resource_type="user",
                outcome=AuditOutcome.FAILURE,
                details={"email": email},
                ip_address=ip_address,
            )
            raise UnauthorizedError("Invalid email or password")

        if not user.is_active:
            raise UnauthorizedError("Account is deactivated. Contact support.")

        # Create refresh token JTI and store it
        jti = generate_id()
        await self._tokens.create(
            user_id=user.id,
            jti=jti,
            expires_days=settings.refresh_token_expire_days,
        )

        # Build token pair
        pair = create_token_pair(user.id, user.email, jti)

        # Update last_login (non-blocking — don't await failure)
        asyncio.create_task(self._users.update_last_login(user.id))

        await self._audit.log(
            AuditAction.USER_LOGIN,
            resource_type="user",
            user_id=user.id,
            resource_id=user.id,
            ip_address=ip_address,
        )

        logger.info("User logged in", user_id=user.id)
        return pair.access_token, pair.refresh_token, user

    # =========================================================================
    # Token Refresh
    # =========================================================================

    async def refresh_tokens(
        self, refresh_token: str
    ) -> tuple[str, str, User]:
        """
        Issue a new token pair in exchange for a valid refresh token.

        REFRESH TOKEN ROTATION:
          Old JTI is revoked → new JTI is issued.
          If a revoked JTI is presented, we revoke ALL tokens for that user
          because this indicates possible token theft.

        Returns (new_access_token, new_refresh_token, User).
        """
        from app.core.config import get_settings
        settings = get_settings()

        # 1. Verify JWT signature and type
        try:
            token_data = decode_refresh_token(refresh_token)
        except UnauthorizedError:
            raise

        # 2. Check JTI in database
        stored = await self._tokens.find_by_jti(token_data.jti)
        if not stored:
            raise UnauthorizedError("Refresh token not found — please log in again")

        if stored.revoked:
            # SECURITY EVENT: revoked token was presented again
            # Could be a replay attack — revoke all tokens for this user
            logger.warning(
                "Revoked refresh token reuse detected — revoking all user tokens",
                user_id=token_data.user_id,
                jti=token_data.jti,
            )
            await self._tokens.revoke_all_for_user(token_data.user_id)
            raise UnauthorizedError("Token reuse detected. All sessions have been invalidated.")

        if stored.is_expired:
            raise UnauthorizedError("Refresh token has expired — please log in again")

        # 3. Revoke old token
        await self._tokens.revoke(token_data.jti)

        # 4. Load user
        user = await self._users.find_by_id(token_data.user_id)
        if not user or not user.is_active:
            raise UnauthorizedError("User account not found or deactivated")

        # 5. Issue new token pair
        new_jti = generate_id()
        await self._tokens.create(
            user_id=user.id,
            jti=new_jti,
            expires_days=settings.refresh_token_expire_days,
        )
        pair = create_token_pair(user.id, user.email, new_jti)

        logger.info("Tokens refreshed", user_id=user.id)
        return pair.access_token, pair.refresh_token, user

    # =========================================================================
    # Logout
    # =========================================================================

    async def logout(
        self,
        refresh_token: str,
        ip_address: str | None = None,
    ) -> None:
        """
        Revoke the refresh token to invalidate the session.

        We do NOT raise if the token is already revoked or expired — the
        user's intent is to log out, and from their perspective that's already
        done.  Idempotent logout is better UX.
        """
        try:
            token_data = decode_refresh_token(refresh_token)
            await self._tokens.revoke(token_data.jti)
            await self._audit.log(
                AuditAction.USER_LOGOUT,
                resource_type="user",
                user_id=token_data.user_id,
                ip_address=ip_address,
            )
            logger.info("User logged out", user_id=token_data.user_id)
        except UnauthorizedError:
            # Token is already expired/invalid — logout is a no-op
            logger.debug("Logout with invalid token — ignoring")

    # =========================================================================
    # Profile
    # =========================================================================

    async def get_user(self, user_id: str) -> User:
        """Fetch the authenticated user's profile."""
        user = await self._users.find_by_id(user_id)
        if not user or not user.is_active:
            raise NotFoundError("User", user_id)
        return user

    async def update_profile(
        self, user_id: str, display_name: str | None
    ) -> User:
        """Update the user's display name."""
        if display_name:
            await self._users.update_profile(user_id, display_name.strip())
        user = await self.get_user(user_id)
        return user
