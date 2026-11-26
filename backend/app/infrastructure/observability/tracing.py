"""
OpenTelemetry Tracing Integration for EKIP.

Provides distributed tracing instrumentation for RAG pipelines, retrieval stages,
LLM generation spans, and asynchronous worker tasks.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Generator, Optional

import structlog
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

logger = structlog.get_logger(__name__)
tracer = trace.get_tracer("ekip.rag", "1.0.0")


@contextmanager
def start_span(
    name: str,
    attributes: Optional[Dict[str, Any]] = None
) -> Generator[trace.Span, None, None]:
    """
    Context manager to start an OpenTelemetry span with standardized attributes.

    Parameters
    ----------
    name : str
        Span name (e.g., 'ekip.rag.retrieval', 'ekip.rag.query_rewrite')
    attributes : Optional[Dict[str, Any]]
        Key-value attributes attached to the span (e.g. org_id, kb_id, query)
    """
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, val in attributes.items():
                if val is not None:
                    # OTel attributes must be primitives or homogeneous lists
                    if isinstance(val, (str, bool, int, float)):
                        span.set_attribute(key, val)
                    else:
                        span.set_attribute(key, str(val))
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise
