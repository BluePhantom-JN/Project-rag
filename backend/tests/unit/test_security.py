"""
Unit tests for core/security.py — JWT and password utilities.

THESE TESTS HAVE ZERO EXTERNAL DEPENDENCIES.
They test pure Python functions using only the standard library and
in-memory operations.  No database, no network, no Docker required.

This is the unit testing philosophy: test one unit of logic in isolation.
"""

from __future__ import annotations

import pytest
from freezegun import freeze_time

from app.core.security import (
    create_access_token,
    create_refresh_token,
    create_token_pair,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from app.core.exceptions import UnauthorizedError


class TestPasswordHashing:
    """Test bcrypt password hashing utilities."""

    def test_hash_is_not_plaintext(self):
        hashed = hash_password("my_secret_password")
        assert hashed != "my_secret_password"

    def test_hash_is_deterministically_verifiable(self):
        plaintext = "hunter2"
        hashed = hash_password(plaintext)
        assert verify_password(plaintext, hashed) is True

    def test_wrong_password_fails_verification(self):
        hashed = hash_password("correct_horse")
        assert verify_password("wrong_horse", hashed) is False

    def test_hash_is_different_each_time(self):
        """bcrypt salting means same input → different hash each call."""
        h1 = hash_password("same_password")
        h2 = hash_password("same_password")
        assert h1 != h2
        # Both should still verify correctly
        assert verify_password("same_password", h1) is True
        assert verify_password("same_password", h2) is True


class TestJWTTokens:
    """Test JWT creation and verification."""

    USER_ID = "user_test_123"
    EMAIL = "test@example.com"
    JTI = "jti_abc_xyz"

    def test_access_token_round_trip(self):
        token = create_access_token(self.USER_ID, self.EMAIL)
        data = decode_access_token(token)
        assert data.user_id == self.USER_ID
        assert data.email == self.EMAIL
        assert data.token_type == "access"

    def test_refresh_token_round_trip(self):
        token = create_refresh_token(self.USER_ID, self.JTI)
        data = decode_refresh_token(token)
        assert data.user_id == self.USER_ID
        assert data.jti == self.JTI
        assert data.token_type == "refresh"

    def test_access_token_rejected_as_refresh(self):
        """Using an access token where a refresh token is expected must fail."""
        access = create_access_token(self.USER_ID, self.EMAIL)
        with pytest.raises(UnauthorizedError, match="Token type mismatch"):
            decode_refresh_token(access)

    def test_refresh_token_rejected_as_access(self):
        """Using a refresh token where an access token is expected must fail."""
        refresh = create_refresh_token(self.USER_ID, self.JTI)
        with pytest.raises(UnauthorizedError, match="Token type mismatch"):
            decode_access_token(refresh)

    def test_tampered_token_is_rejected(self):
        token = create_access_token(self.USER_ID, self.EMAIL)
        # Flip a character in the signature segment to guarantee signature mismatch
        parts = token.split(".")
        tampered_sig = ("b" if parts[2][0] != "b" else "c") + parts[2][1:]
        tampered = f"{parts[0]}.{parts[1]}.{tampered_sig}"
        with pytest.raises(UnauthorizedError):
            decode_access_token(tampered)

    def test_token_pair_contains_both_tokens(self):
        pair = create_token_pair(self.USER_ID, self.EMAIL, self.JTI)
        assert pair.access_token
        assert pair.refresh_token
        assert pair.token_type == "bearer"
        assert pair.expires_in > 0
        # Verify both tokens are independently decodeable
        assert decode_access_token(pair.access_token).user_id == self.USER_ID
        assert decode_refresh_token(pair.refresh_token).jti == self.JTI
