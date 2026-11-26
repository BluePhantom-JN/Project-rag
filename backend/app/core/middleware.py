"""
HTTP middleware for EKIP.

WHAT IS MIDDLEWARE?
===================
Middleware wraps every incoming request and outgoing response.  It runs
before your route handler is called and after it returns.  This is the
right place for cross-cutting concerns that apply to ALL endpoints:
  - Generating a unique request ID
  - Attaching a correlation ID (from an upstream system or generated fresh)
  - Recording request timing
  - Injecting observability context (structlog, OpenTelemetry)

WHY NOT put this logic in every route?
=======================================
DRY — if 50 routes all need a request_id header, putting it in one
middleware means one place to maintain and test.

Middleware execution order = registration order (LIFO):
  RequestContextMiddleware runs first (outermost)
  TimingMiddleware runs second (innermost)
"""

from __future__ import annotations

import time
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Attach a unique request_id and correlation_id to every request.

    request_id    — generated fresh for each HTTP request.
    correlation_id — forwarded from the X-Correlation-ID header when present
                     (e.g. set by an upstream API gateway or Angular interceptor),
                     or generated fresh if absent.

    Both IDs are:
      1. Stored on request.state for use by route handlers.
      2. Bound into the structlog context so every log line in this request
         automatically includes them — no manual passing required.
      3. Returned in response headers so the Angular client can display them
         in error messages and include them in support tickets.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = str(uuid.uuid4())
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())

        # Attach to request state (accessible in routes via request.state)
        request.state.request_id = request_id
        request.state.correlation_id = correlation_id

        # Bind to structlog context — clears automatically at end of async scope
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            correlation_id=correlation_id,
            http_method=request.method,
            http_path=request.url.path,
        )

        response = await call_next(request)

        # Echo the IDs back so the client can correlate its logs with ours
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id

        return response


class TimingMiddleware(BaseHTTPMiddleware):
    """
    Measure and record total request processing time.

    Adds X-Process-Time-Ms header to every response.
    Also logs the request outcome (method, path, status, duration) at INFO
    level — forming a simple access log in structured JSON format.

    WHY measure here and not in Prometheus?
    Both.  This middleware gives us the header (useful for debugging from the
    browser) and a log line.  The Prometheus middleware (starlette-prometheus)
    provides histogram metrics for dashboards.  They serve different audiences.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Process-Time-Ms"] = str(duration_ms)

        # Structured access log — skips health check to reduce log noise
        if request.url.path not in ("/api/v1/health", "/metrics"):
            structlog.get_logger("access").info(
                "HTTP request",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )

        return response
