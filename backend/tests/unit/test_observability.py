"""
Unit tests for Prometheus metrics instrumentation and OpenTelemetry tracing.
"""

from __future__ import annotations

import time
import pytest

from app.infrastructure.observability.metrics import (
    record_eval_metric,
    record_retrieved_chunks,
    record_tokens,
    track_generation_duration,
    track_ingestion_stage,
    track_query_duration,
    track_retrieval_duration,
)
from app.infrastructure.observability.tracing import start_span


def test_record_tokens_and_chunks():
    # Recording metrics should succeed without raising exceptions
    record_tokens("org-test", "gemini-2.0-flash", prompt_tokens=150, completion_tokens=75)
    record_retrieved_chunks("org-test", strategy="hybrid", count=10)
    record_eval_metric("org-test", "faithfulness", 0.95)


def test_track_durations():
    with track_query_duration("org-test", strategy="hybrid"):
        time.sleep(0.01)

    with track_retrieval_duration("org-test", strategy="dense"):
        time.sleep(0.01)

    with track_generation_duration("org-test", model="gemini-2.0-flash"):
        time.sleep(0.01)

    with track_ingestion_stage("org-test", stage="chunk"):
        time.sleep(0.01)


def test_track_query_duration_records_error():
    with pytest.raises(ValueError):
        with track_query_duration("org-test", strategy="hybrid"):
            raise ValueError("Intentional error for metric recording")


def test_start_span_context_manager():
    with start_span("test.rag.span", {"org_id": "org-test", "sample_int": 42}) as span:
        assert span is not None
