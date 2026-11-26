"""
Custom exception hierarchy and FastAPI exception handlers.

DESIGN: Why a custom exception hierarchy?
==========================================
FastAPI's built-in HTTPException carries only a status code and detail string.
For an enterprise API we need:
  - Machine-readable error codes  (e.g. "DOCUMENT_NOT_FOUND")
  - Structured error payloads that the Angular client can pattern-match on
  - Correlation IDs in every error response so support teams can trace logs
  - A single place to control the response shape — not scattered across routes

The hierarchy:
  EKIPException (base)
    ├── NotFoundError            → 404
    ├── UnauthorizedError        → 401
    ├── ForbiddenError           → 403
    ├── ConflictError            → 409
    ├── ValidationError          → 422
    ├── RateLimitError           → 429
    ├── ServiceUnavailableError  → 503
    └── InternalError            → 500

The global exception handler translates every EKIPException into the
standard ApiErrorResponse Pydantic model.  Routes never call HTTPException
directly — they raise domain exceptions, keeping HTTP concerns out of
business logic.
"""

from __future__ import annotations

import traceback
from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)


# =============================================================================
# Base Exception
# =============================================================================

class EKIPException(Exception):
    """
    Base exception for all application-level errors.

    Parameters
    ----------
    message:    Human-readable description shown to the caller.
    code:       Machine-readable error code (SCREAMING_SNAKE_CASE).
    status_code: HTTP status code to return.
    details:    Optional dict with additional context (safe to expose to clients).
    """

    def __init__(
        self,
        message: str,
        code: str = "EKIP_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


# =============================================================================
# Domain Exceptions
# =============================================================================

class NotFoundError(EKIPException):
    """Resource does not exist or is not accessible to the caller."""

    def __init__(self, resource: str, resource_id: str | None = None) -> None:
        detail = f"{resource} not found"
        if resource_id:
            detail = f"{resource} '{resource_id}' not found"
        super().__init__(
            message=detail,
            code=f"{resource.upper().replace(' ', '_')}_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class UnauthorizedError(EKIPException):
    """Request lacks valid authentication credentials."""

    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(
            message=message,
            code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenError(EKIPException):
    """Authenticated user does not have permission for this action."""

    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class ConflictError(EKIPException):
    """Request conflicts with existing data (duplicate, state mismatch)."""

    def __init__(self, message: str, code: str = "CONFLICT") -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_409_CONFLICT,
        )


class AppValidationError(EKIPException):
    """
    Business-rule validation failure (distinct from Pydantic schema validation).

    Example: attempting to change a KB's embedding dimensions after documents
    have already been indexed — schema is valid, but the operation is forbidden
    by domain rules.
    """

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )


# Convenient alias
ValidationError = AppValidationError


class RateLimitError(EKIPException):
    """Too many requests from this user or organization."""

    def __init__(self, message: str = "Rate limit exceeded. Please try again later.") -> None:
        super().__init__(
            message=message,
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


class ServiceUnavailableError(EKIPException):
    """A required downstream service is unavailable."""

    def __init__(self, service: str, message: str | None = None) -> None:
        super().__init__(
            message=message or f"{service} is currently unavailable",
            code="SERVICE_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details={"service": service},
        )


class InternalError(EKIPException):
    """Unexpected internal error — details are logged but NOT returned to the client."""

    def __init__(self, message: str = "An unexpected error occurred") -> None:
        super().__init__(
            message=message,
            code="INTERNAL_SERVER_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# =============================================================================
# Standard Error Response Shape
# =============================================================================

def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build a consistent JSON error payload."""
    request_id = getattr(request.state, "request_id", "unknown")
    body: dict[str, Any] = {
        "success": False,
        "data": None,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
        "request_id": request_id,
    }
    return JSONResponse(status_code=status_code, content=body)


# =============================================================================
# Exception Handlers — registered onto the FastAPI app in main.py
# =============================================================================

async def ekip_exception_handler(request: Request, exc: EKIPException) -> JSONResponse:
    """Handle all application-domain exceptions uniformly."""
    # Log at WARNING for client errors, ERROR for server errors
    if exc.status_code >= 500:
        logger.error(
            "Internal error",
            code=exc.code,
            message=exc.message,
            path=str(request.url.path),
            request_id=getattr(request.state, "request_id", None),
        )
    else:
        logger.warning(
            "Client error",
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            path=str(request.url.path),
        )
    return _error_response(request, exc.status_code, exc.code, exc.message, exc.details)


async def pydantic_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    Handle Pydantic schema validation errors from request bodies/params.

    Pydantic's errors are translated into a consistent shape.
    We expose field-level detail to help clients fix malformed requests.
    """
    field_errors = []
    for error in exc.errors():
        field_errors.append({
            "field": " → ".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        })

    logger.info(
        "Request validation failed",
        field_count=len(field_errors),
        path=str(request.url.path),
    )
    return _error_response(
        request,
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "REQUEST_VALIDATION_ERROR",
        "Request body or parameters failed validation",
        {"fields": field_errors},
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle Starlette/FastAPI built-in HTTP exceptions (404, 405, etc.)."""
    code_map = {
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
    }
    code = code_map.get(exc.status_code, "HTTP_ERROR")
    return _error_response(request, exc.status_code, code, str(exc.detail))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catch-all for any exception not handled above.

    IMPORTANT: We log the full traceback server-side but return only a generic
    message to the client.  Exposing internal stack traces leaks implementation
    details that attackers can use to craft targeted exploits.
    """
    logger.error(
        "Unhandled exception",
        exception_type=type(exc).__name__,
        traceback=traceback.format_exc(),
        path=str(request.url.path),
        request_id=getattr(request.state, "request_id", None),
    )
    return _error_response(
        request,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_SERVER_ERROR",
        "An unexpected error occurred. Please try again or contact support.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all exception handlers on the FastAPI application."""
    app.add_exception_handler(EKIPException, ekip_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, pydantic_validation_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
