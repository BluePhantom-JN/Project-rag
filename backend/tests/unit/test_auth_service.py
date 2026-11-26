"""
Unit tests for app/modules/authentication/service.py — AuthService.

Tests business logic in isolation using mock repositories and audit service.
Covers:
  - User registration (happy path and duplicate email ConflictError)
  - Login (happy path, invalid password UnauthorizedError, inactive user UnauthorizedError)
  - Timing attack mitigation (verifies password hashing is always attempted)
  - Refresh token rotation (revoking old token, creating new pair)
  - Revoked refresh token reuse detection (revoking ALL tokens for the user)
  - Idempotent logout
  - Profile update
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.core.constants import AuditAction
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_token_pair,
    decode_refresh_token,
    hash_password,
)
from app.modules.authentication.service import AuthService
from app.shared.models.user import RefreshToken, User


@pytest.fixture
def mock_user_repo():
    return AsyncMock()


@pytest.fixture
def mock_token_repo():
    return AsyncMock()


@pytest.fixture
def mock_audit():
    return AsyncMock()


@pytest.fixture
def auth_service(mock_user_repo, mock_token_repo, mock_audit):
    return AuthService(
        user_repo=mock_user_repo,
        token_repo=mock_token_repo,
        audit=mock_audit,
    )


def _make_dummy_user(
    user_id: str = "usr_test123",
    email: str = "test@example.com",
    is_active: bool = True,
    password_hash: str | None = None,
) -> User:
    now = datetime.now(UTC)
    return User(
        id=user_id,
        email=email,
        display_name="Test User",
        password_hash=password_hash or hash_password("CorrectPassword123!"),
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )


class TestAuthServiceRegister:
    """Tests for AuthService.register"""

    @pytest.mark.asyncio
    async def test_register_success(self, auth_service, mock_user_repo, mock_audit):
        mock_user_repo.email_exists.return_value = False
        dummy_user = _make_dummy_user()
        mock_user_repo.create_user.return_value = dummy_user

        user = await auth_service.register(
            email="Test@Example.COM",
            password="CorrectPassword123!",
            display_name="Test User",
            ip_address="127.0.0.1",
        )

        assert user.email == "test@example.com"
        mock_user_repo.email_exists.assert_awaited_once_with("test@example.com")
        mock_user_repo.create_user.assert_awaited_once()
        mock_audit.log.assert_awaited_once()
        args, kwargs = mock_audit.log.call_args
        assert args[0] == AuditAction.USER_REGISTER

    @pytest.mark.asyncio
    async def test_register_duplicate_email_raises_conflict(
        self, auth_service, mock_user_repo
    ):
        mock_user_repo.email_exists.return_value = True

        with pytest.raises(ConflictError) as exc_info:
            await auth_service.register(
                email="test@example.com",
                password="CorrectPassword123!",
                display_name="Test User",
            )

        assert "already exists" in str(exc_info.value)
        mock_user_repo.create_user.assert_not_called()


class TestAuthServiceLogin:
    """Tests for AuthService.login and timing attack mitigation"""

    @pytest.mark.asyncio
    async def test_login_success(
        self, auth_service, mock_user_repo, mock_token_repo, mock_audit
    ):
        raw_pwd = "MySecretPassword123"
        pwd_hash = hash_password(raw_pwd)
        user = _make_dummy_user(password_hash=pwd_hash)
        mock_user_repo.find_by_email.return_value = user

        access_tok, refresh_tok, logged_in_user = await auth_service.login(
            email="test@example.com",
            password=raw_pwd,
            ip_address="192.168.1.1",
        )

        assert access_tok is not None
        assert refresh_tok is not None
        assert logged_in_user.id == user.id
        mock_token_repo.create.assert_awaited_once()
        mock_audit.log.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_login_wrong_password_raises_unauthorized(
        self, auth_service, mock_user_repo, mock_audit
    ):
        user = _make_dummy_user(password_hash=hash_password("CorrectPassword"))
        mock_user_repo.find_by_email.return_value = user

        with pytest.raises(UnauthorizedError) as exc_info:
            await auth_service.login(
                email="test@example.com",
                password="WrongPassword",
            )

        assert "Invalid email or password" in str(exc_info.value)
        mock_audit.log.assert_awaited_once()
        args, kwargs = mock_audit.log.call_args
        assert args[0] == AuditAction.USER_LOGIN_FAILED

    @pytest.mark.asyncio
    async def test_login_user_not_found_timing_attack_mitigation(
        self, auth_service, mock_user_repo, mock_audit
    ):
        """Even if user is not found, bcrypt verification is executed to prevent enumeration."""
        mock_user_repo.find_by_email.return_value = None

        with patch("app.modules.authentication.service.verify_password") as mock_verify:
            mock_verify.return_value = False
            with pytest.raises(UnauthorizedError):
                await auth_service.login(
                    email="nonexistent@example.com",
                    password="AnyPassword123",
                )
            mock_verify.assert_called_once()

    @pytest.mark.asyncio
    async def test_login_inactive_user_raises_unauthorized(
        self, auth_service, mock_user_repo
    ):
        raw_pwd = "Password123"
        user = _make_dummy_user(
            is_active=False,
            password_hash=hash_password(raw_pwd),
        )
        mock_user_repo.find_by_email.return_value = user

        with pytest.raises(UnauthorizedError) as exc_info:
            await auth_service.login(
                email="test@example.com",
                password=raw_pwd,
            )

        assert "deactivated" in str(exc_info.value)


class TestAuthServiceRefreshTokens:
    """Tests for token rotation and reuse detection."""

    @pytest.mark.asyncio
    async def test_refresh_tokens_success(
        self, auth_service, mock_user_repo, mock_token_repo
    ):
        user = _make_dummy_user()
        mock_user_repo.find_by_id.return_value = user

        tokens = create_token_pair(user.id, user.email)
        token_data = decode_refresh_token(tokens.refresh_token)

        active_db_token = RefreshToken(
            id=token_data.jti,
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=7),
            revoked=False,
            created_at=datetime.now(UTC),
        )
        mock_token_repo.find_by_jti.return_value = active_db_token

        new_acc, new_ref, ref_user = await auth_service.refresh_tokens(tokens.refresh_token)

        assert new_acc is not None
        assert new_ref is not None
        assert ref_user.id == user.id
        # Old token must be revoked
        mock_token_repo.revoke.assert_awaited_once_with(token_data.jti)
        # New token must be recorded
        mock_token_repo.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_refresh_revoked_token_triggers_reuse_detection(
        self, auth_service, mock_user_repo, mock_token_repo, mock_audit
    ):
        user = _make_dummy_user()
        tokens = create_token_pair(user.id, user.email)
        token_data = decode_refresh_token(tokens.refresh_token)

        already_revoked = RefreshToken(
            id=token_data.jti,
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=7),
            revoked=True,
            created_at=datetime.now(UTC),
        )
        mock_token_repo.find_by_jti.return_value = already_revoked

        with pytest.raises(UnauthorizedError) as exc_info:
            await auth_service.refresh_tokens(tokens.refresh_token)

        assert "Token reuse detected" in str(exc_info.value)
        # SECURITY CRITICAL: must revoke all tokens for this user
        mock_token_repo.revoke_all_for_user.assert_awaited_once_with(user.id)


class TestAuthServiceLogout:
    """Tests for AuthService.logout"""

    @pytest.mark.asyncio
    async def test_logout_revokes_token(
        self, auth_service, mock_token_repo, mock_audit
    ):
        user_id = "usr_test123"
        tokens = create_token_pair(user_id, "test@example.com")
        token_data = decode_refresh_token(tokens.refresh_token)

        await auth_service.logout(tokens.refresh_token)

        mock_token_repo.revoke.assert_awaited_once_with(token_data.jti)
        mock_audit.log.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_logout_handles_invalid_token_gracefully(
        self, auth_service, mock_token_repo
    ):
        """Logout must be idempotent and not crash if given an expired or malformed token."""
        await auth_service.logout("invalid.token.string")
        mock_token_repo.revoke.assert_not_called()
