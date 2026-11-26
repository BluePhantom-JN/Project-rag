"""
Authentication routes — /api/v1/auth/*

ROUTE LAYER RESPONSIBILITIES
==============================
Routes should be THIN:
  ✅ Parse and validate request body (Pydantic does this automatically)
  ✅ Call the service
  ✅ Build the response (ApiResponse wrapper)
  ✅ Set HTTP status codes

Routes should NOT:
  ❌ Contain business logic (password hashing, duplicate checks)
  ❌ Access the database directly
  ❌ Catch domain exceptions (they bubble to global exception handlers)

IP ADDRESS EXTRACTION
======================
We extract client IP for audit logging and rate limiting.  Behind a reverse
proxy or load balancer, the real client IP is in X-Forwarded-For header,
not request.client.host.  We read both and prefer X-Forwarded-For.

IMPORTANT: X-Forwarded-For can be spoofed by clients.  For security-critical
IP blocking, use a trusted proxy header configured at the infrastructure level.
For audit logging purposes, it's acceptable to log the forwarded IP.
"""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request, status

from app.api.v1.dependencies.auth import CurrentUser, get_auth_service
from app.api.v1.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UpdateProfileRequest,
    UserOut,
)
from app.api.v1.schemas.common import ApiResponse
from app.modules.authentication.service import AuthService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/auth")


def _get_client_ip(request: Request) -> str | None:
    """Extract client IP, preferring X-Forwarded-For from trusted proxies."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


# =============================================================================
# POST /auth/register
# =============================================================================

@router.post(
    "/register",
    response_model=ApiResponse[RegisterResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    body: RegisterRequest,
    request: Request,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[RegisterResponse]:
    """
    Create a new user account.

    - Email must be unique.
    - Password is bcrypt-hashed — the plaintext is never stored.
    - After registration, the user must log in to receive tokens.
    - In Phase 12, this will trigger an email verification flow.
    """
    user = await auth_svc.register(
        email=body.email,
        password=body.password,
        display_name=body.display_name,
        ip_address=_get_client_ip(request),
    )
    return ApiResponse(data=RegisterResponse(user=UserOut(**user.to_public_dict())))


# =============================================================================
# POST /auth/login
# =============================================================================

@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
    summary="Authenticate and receive access + refresh tokens",
)
async def login(
    body: LoginRequest,
    request: Request,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[TokenResponse]:
    """
    Authenticate with email and password.

    Returns a JWT access token (short-lived) and a refresh token (long-lived).
    Store the refresh token securely — it can be used to obtain new access tokens.

    Security note: We do not distinguish between "user not found" and "wrong
    password" in the error message — both return "Invalid email or password"
    to prevent email enumeration attacks.
    """
    from app.core.config import get_settings
    settings = get_settings()

    access_token, refresh_token, user = await auth_svc.login(
        email=body.email,
        password=body.password,
        ip_address=_get_client_ip(request),
    )
    return ApiResponse(
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserOut(**user.to_public_dict()),
        )
    )


# =============================================================================
# POST /auth/refresh
# =============================================================================

@router.post(
    "/refresh",
    response_model=ApiResponse[TokenResponse],
    summary="Exchange a refresh token for a new token pair",
)
async def refresh_tokens(
    body: RefreshRequest,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[TokenResponse]:
    """
    Issue a new access token + refresh token using a valid refresh token.

    The old refresh token is immediately revoked (rotation).
    If a revoked token is presented, all sessions are invalidated.
    """
    from app.core.config import get_settings
    settings = get_settings()

    access_token, refresh_token, user = await auth_svc.refresh_tokens(body.refresh_token)
    return ApiResponse(
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserOut(**user.to_public_dict()),
        )
    )


# =============================================================================
# POST /auth/logout
# =============================================================================

@router.post(
    "/logout",
    response_model=ApiResponse[None],
    summary="Invalidate the refresh token (logout)",
)
async def logout(
    body: LogoutRequest,
    request: Request,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[None]:
    """
    Revoke the provided refresh token to log the user out.

    The access token continues to work until it expires (up to 60 minutes).
    For immediate full revocation, the client should also discard the access token.
    In Phase 12, we can add access token blacklisting via Redis for instant revocation.
    """
    await auth_svc.logout(
        refresh_token=body.refresh_token,
        ip_address=_get_client_ip(request),
    )
    return ApiResponse(data=None)


# =============================================================================
# GET /auth/me
# =============================================================================

@router.get(
    "/me",
    response_model=ApiResponse[UserOut],
    summary="Get the authenticated user's profile",
)
async def get_me(
    current_user: CurrentUser,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[UserOut]:
    """Return the profile of the currently authenticated user."""
    user = await auth_svc.get_user(current_user.user_id)
    return ApiResponse(data=UserOut(**user.to_public_dict()))


# =============================================================================
# PUT /auth/me
# =============================================================================

@router.put(
    "/me",
    response_model=ApiResponse[UserOut],
    summary="Update the authenticated user's profile",
)
async def update_me(
    body: UpdateProfileRequest,
    current_user: CurrentUser,
    auth_svc: AuthService = Depends(get_auth_service),
) -> ApiResponse[UserOut]:
    """Update display name.  Email changes require verification (Phase 12)."""
    user = await auth_svc.update_profile(current_user.user_id, body.display_name)
    return ApiResponse(data=UserOut(**user.to_public_dict()))
