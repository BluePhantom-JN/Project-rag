"""
Shared Pydantic response schemas used across all API endpoints.

DESIGN: Why a standard response envelope?
==========================================
Every EKIP API response wraps its data in a consistent envelope:

  {
    "success": true,
    "data": { ... },
    "error": null,
    "request_id": "uuid",
    "timestamp": "ISO-8601"
  }

Benefits:
  1. The Angular HTTP interceptor can check 'success' once globally rather
     than per-endpoint.
  2. Pagination is always in the same place — no hunting for 'page' vs 'meta'
     vs 'pagination' across different endpoints.
  3. Error shape is predictable — the client can render errors uniformly.
  4. request_id enables end-to-end log correlation.

TypeVar T makes ApiResponse generic:
  ApiResponse[UserOut]
  ApiResponse[list[DocumentOut]]
  ApiResponse[None]  — for 204-equivalent responses
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


# =============================================================================
# Standard response wrappers
# =============================================================================

class ApiResponse(BaseModel, Generic[T]):
    """
    Generic success response envelope.

    Usage in a route:
        return ApiResponse(data=user_out)

    Usage with explicit type annotation:
        async def get_user() -> ApiResponse[UserOut]:
            ...
    """

    success: bool = True
    data: T
    error: None = None
    request_id: str = ""       # Filled by middleware / route
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    model_config = {"arbitrary_types_allowed": True}


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict = Field(default_factory=dict)


class ApiErrorResponse(BaseModel):
    """Standard error envelope — mirrors the shape built in exceptions.py."""
    success: bool = False
    data: None = None
    error: ErrorDetail
    request_id: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


# =============================================================================
# Pagination
# =============================================================================

class PaginationMeta(BaseModel):
    """Pagination metadata included in list responses."""
    page: int
    page_size: int
    total: int
    total_pages: int

    @classmethod
    def from_total(cls, total: int, page: int, page_size: int) -> "PaginationMeta":
        total_pages = max(1, (total + page_size - 1) // page_size)
        return cls(page=page, page_size=page_size, total=total, total_pages=total_pages)


class PaginatedResponse(BaseModel, Generic[T]):
    """
    Paginated list response envelope.

    Usage:
        return PaginatedResponse(
            data=documents,
            pagination=PaginationMeta.from_total(total=142, page=2, page_size=20),
        )
    """
    success: bool = True
    data: list[T]
    pagination: PaginationMeta
    error: None = None
    request_id: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    model_config = {"arbitrary_types_allowed": True}


# =============================================================================
# Health Check schemas
# =============================================================================

class DependencyHealth(BaseModel):
    name: str
    status: str          # "healthy" | "degraded" | "unhealthy"
    latency_ms: float | None = None
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str          # "healthy" | "degraded" | "unhealthy"
    version: str
    environment: str
    dependencies: list[DependencyHealth]
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
