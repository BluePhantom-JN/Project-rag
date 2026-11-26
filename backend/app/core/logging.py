"""
Structured application logging using structlog.

THEORY: Structured vs. Unstructured Logging
============================================
Traditional logging produces free-text lines:
  "2024-01-01 10:00:00 ERROR Failed to process document doc_123"

Structured logging produces machine-parseable JSON:
  {"timestamp": "2024-01-01T10:00:00Z", "level": "error",
   "event": "Failed to process document", "doc_id": "doc_123",
   "org_id": "org_abc", "request_id": "req_xyz", "duration_ms": 234}

The JSON format is consumed directly by Grafana Loki, AWS CloudWatch,
Datadog, and similar log aggregation systems — no regex parsing required.
Querying becomes "find all errors for org_id = org_abc" rather than grep.

WHY structlog?
==============
structlog's context-binding API lets us attach fields (request_id, org_id,
user_id) once at the start of a request and have them appear on every
subsequent log line in that request's scope — without passing a logger
object through every function call.  This is called "contextvars integration"
and uses Python's contextvars module (async-safe, unlike threading.local).

NEVER log:
  - API keys or secrets
  - Passwords or password hashes
  - JWT tokens (access or refresh)
  - Unrestricted document content (may contain PII)
  - Full stack traces in production responses (log server-side only)
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.types import EventDict, WrappedLogger

from app.core.config import get_settings


def _add_severity_key(
    logger: WrappedLogger,
    method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """
    Map structlog level names to Google Cloud / GCP severity field.

    Cloud logging platforms often use 'severity' instead of 'level'.
    Adding both makes logs compatible with multiple backends without
    post-processing.
    """
    level = event_dict.get("level", method_name).upper()
    event_dict["severity"] = level
    return event_dict


def _drop_color_message(
    logger: WrappedLogger,
    method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """Remove uvicorn's internal color_message field from access logs."""
    event_dict.pop("color_message", None)
    return event_dict


def configure_logging() -> None:
    """
    Configure structlog and standard library logging.

    Call once at application startup (in app lifespan).

    In development  → pretty, colored, human-readable output via ConsoleRenderer.
    In staging/prod → compact JSON output via JSONRenderer.

    Both share the same processing chain so behavior is predictable across
    environments — only the final renderer changes.
    """
    settings = get_settings()
    is_dev = settings.app_env == "development"

    # ------------------------------------------------------------------
    # Shared processors applied to every log event regardless of renderer
    # ------------------------------------------------------------------
    shared_processors: list[Any] = [
        # Add log level as a field
        structlog.stdlib.add_log_level,
        # Add logger name (class or module)
        structlog.stdlib.add_logger_name,
        # Add ISO-8601 timestamp
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        # Inject contextvars (request_id, org_id, user_id bound per request)
        structlog.contextvars.merge_contextvars,
        # Format exception info into the event dict
        structlog.processors.format_exc_info,
        # Render stack_info if present
        structlog.processors.StackInfoRenderer(),
        # Cloud-compatible severity field
        _add_severity_key,
        # Remove uvicorn internal fields
        _drop_color_message,
    ]

    if is_dev:
        # Human-readable console output for local development
        renderer: Any = structlog.dev.ConsoleRenderer(colors=True)
    else:
        # Machine-parseable JSON for staging and production
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=shared_processors + [
            # Prepare the event dict for the final renderer
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # ------------------------------------------------------------------
    # Wire standard library logging through structlog
    # (uvicorn, motor, aiokafka, etc. all use stdlib logging)
    # ------------------------------------------------------------------
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(settings.log_level)

    # Quiet noisy libraries in non-debug mode
    if not settings.debug:
        logging.getLogger("motor").setLevel(logging.WARNING)
        logging.getLogger("aiokafka").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """
    Return a structlog logger bound to the given name.

    Usage:
        logger = get_logger(__name__)
        logger.info("Document processed", doc_id=doc.id, chunks=42)
    """
    return structlog.get_logger(name)
