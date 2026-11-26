"""
Authentication utilities — JWT creation/verification and password hashing.

THEORY: JSON Web Tokens (JWT)
==============================
A JWT is a compact, URL-safe token consisting of three Base64-encoded parts
separated by dots:

  HEADER.PAYLOAD.SIGNATURE

  Header:    {"alg": "HS256", "typ": "JWT"}
  Payload:   {"sub": "user_id", "exp": 1700003600, ...}
  Signature: HMAC-SHA256(base64(header) + "." + base64(payload), secret_key)

The signature is computed using our JWT_SECRET_KEY.  Anyone who knows the key
can verify the token.  Anyone who does NOT know the key cannot forge one.

IMPORTANT: JWT payloads are Base64-encoded, NOT encrypted.  Anyone who
captures the token can read its claims.  NEVER put sensitive data (passwords,
PII) in a JWT payload.  The token is only "secure" in the sense that its
signature cannot be forged without the secret key.

WHY two tokens (access + refresh)?
====================================
Access token  — short-lived (60 min).  Used on every API call.  If stolen,
                expires quickly so the attacker's window is small.
Refresh token — long-lived (7 days).  Used ONLY to obtain a new access token.
                Stored securely (httpOnly cookie or secure storage), never
                sent to regular API endpoints.

This design limits the damage of a stolen access token to its remaining
lifetime, without requiring the user to log in every hour.

THEORY: Password Hashing with bcrypt
======================================
We never store plaintext passwords.  bcrypt applies a one-way hash function
with an adaptive cost factor (work factor).  As hardware gets faster, we can
increase the work factor to keep brute-force attacks expensive.

bcrypt automatically handles salting — a random value appended before hashing
that prevents rainbow table attacks (precomputed hash → password lookups).

Argon2 is theoretically stronger but bcrypt is well-understood, widely
audited, and supported by passlib.  We document the migration path.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from jose import JWTError, jwt
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

# ---------------------------------------------------------------------------
# Password hashing (Direct bcrypt implementation to prevent passlib wrap bug)
# ---------------------------------------------------------------------------

def hash_password(plaintext: str) -> str:
    """Return a bcrypt hash of *plaintext*.  Safe to store in the database."""
    pwd_bytes = plaintext.encode("utf-8")[:72]
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plaintext: str, hashed: str) -> bool:
    """
    Return True if *plaintext* matches *hashed*.

    Uses constant-time comparison internally in bcrypt C-extension to prevent
    timing attacks (an attacker measuring response time cannot deduce partial matches).
    """
    try:
        pwd_bytes = plaintext.encode("utf-8")[:72]
        hash_bytes = hashed.encode("utf-8")
        return bcrypt.checkpw(pwd_bytes, hash_bytes)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Token models
# ---------------------------------------------------------------------------

class TokenPair(BaseModel):
    """Access token + refresh token returned on successful login."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # Access token lifetime in seconds


class AccessTokenData(BaseModel):
    """Claims decoded from a valid access token."""
    user_id: str          # maps to JWT 'sub' claim
    email: str
    token_type: str = "access"


class RefreshTokenData(BaseModel):
    """Claims decoded from a valid refresh token."""
    user_id: str
    jti: str              # JWT ID — unique per token; used for revocation
    token_type: str = "refresh"


# ---------------------------------------------------------------------------
# Token creation
# ---------------------------------------------------------------------------

def _create_token(claims: dict[str, Any], expires_delta: timedelta) -> str:
    """Internal helper — build and sign a JWT."""
    settings = get_settings()
    payload = claims.copy()
    payload["iat"] = datetime.now(UTC)
    payload["exp"] = datetime.now(UTC) + expires_delta
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: str, email: str) -> str:
    """
    Create a short-lived access token.

    The 'sub' (subject) claim is the user_id — a stable, non-guessable
    identifier.  We also include email for display purposes; it is NOT
    used for database lookups (users can change their email, so we always
    resolve to the database record by user_id).
    """
    settings = get_settings()
    return _create_token(
        claims={
            "sub": user_id,
            "email": email,
            "type": "access",
        },
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user_id: str, jti: str) -> str:
    """
    Create a long-lived refresh token with a unique JTI.

    The JTI (JWT ID) is stored in the database on issue and deleted on logout.
    This enables single-use refresh tokens and logout-everywhere functionality.
    """
    settings = get_settings()
    return _create_token(
        claims={
            "sub": user_id,
            "jti": jti,
            "type": "refresh",
        },
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
    )


def create_token_pair(user_id: str, email: str, jti: str | None = None) -> TokenPair:
    """Create both tokens and return them together."""
    from app.shared.utilities.ids import generate_id
    token_jti = jti or generate_id()
    settings = get_settings()
    access = create_access_token(user_id, email)
    refresh = create_refresh_token(user_id, token_jti)
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------

def decode_access_token(token: str) -> AccessTokenData:
    """
    Decode and validate an access token.

    Raises UnauthorizedError on:
      - Invalid signature (tampered or wrong secret)
      - Expired token
      - Wrong token type (e.g. refresh token used as access token)
      - Malformed JWT structure
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired access token") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Token type mismatch — expected access token")

    user_id = payload.get("sub")
    email = payload.get("email")
    if not user_id or not email:
        raise UnauthorizedError("Token is missing required claims")

    return AccessTokenData(user_id=user_id, email=email)


def decode_refresh_token(token: str) -> RefreshTokenData:
    """
    Decode and validate a refresh token.

    Raises UnauthorizedError on any validation failure.
    The caller is responsible for verifying the JTI against the database
    (to detect revoked tokens / logout scenarios).
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired refresh token") from exc

    if payload.get("type") != "refresh":
        raise UnauthorizedError("Token type mismatch — expected refresh token")

    user_id = payload.get("sub")
    jti = payload.get("jti")
    if not user_id or not jti:
        raise UnauthorizedError("Refresh token is missing required claims")

    return RefreshTokenData(user_id=user_id, jti=jti)
