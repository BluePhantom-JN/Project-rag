"""
Prometheus Metrics Registry and Observability for EKIP.

Defines domain-specific metrics for RAG operations, vector retrieval,
LLM token consumption, document ingestion stages, and evaluation scores.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Generator, Optional

from prometheus_client import Counter, Histogram, REGISTRY

# --- RAG Retrieval & Generation Metrics --------------------------------------

RAG_QUERY_DURATION_SECONDS = Histogram(
    "rag_query_duration_seconds",
    "End-to-end latency of conversational RAG queries in seconds",
    ["org_id", "strategy", "status"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.0, 3.5, 5.0, 10.0, 20.0],
)

RAG_RETRIEVAL_DURATION_SECONDS = Histogram(
    "rag_retrieval_duration_seconds",
    "Latency of vector/hybrid retrieval stage in seconds",
    ["org_id", "strategy"],
    buckets=[0.02, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

RAG_GENERATION_DURATION_SECONDS = Histogram(
    "rag_generation_duration_seconds",
    "Latency of LLM answer generation in seconds",
    ["org_id", "model"],
    buckets=[0.2, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0],
)

RAG_TOKENS_TOTAL = Counter(
    "rag_tokens_total",
    "Total token consumption across RAG operations",
    ["org_id", "model", "token_type"],  # token_type: prompt | completion
)

RAG_RETRIEVAL_CHUNKS_TOTAL = Counter(
    "rag_retrieval_chunks_total",
    "Total number of candidate chunks retrieved from vector storage",
    ["org_id", "strategy"],
)

# --- Document Ingestion Metrics ----------------------------------------------

DOCUMENT_INGESTION_STAGE_DURATION_SECONDS = Histogram(
    "document_ingestion_stage_duration_seconds",
    "Latency of individual ingestion pipeline stages in seconds",
    ["org_id", "stage", "status"],  # stage: parse | chunk | embed | index
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0, 60.0],
)

DOCUMENT_CHUNKS_INDEXED_TOTAL = Counter(
    "document_chunks_indexed_total",
    "Total number of text chunks indexed into vector storage",
    ["org_id", "content_type"],
)

# --- Evaluation Quality Metrics ----------------------------------------------

RAG_EVAL_METRIC_SCORE = Histogram(
    "rag_eval_metric_score",
    "Distribution of automated evaluation scores (0.0 to 1.0)",
    ["org_id", "metric_name"],
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
)


# --- Measurement Helpers & Context Managers ----------------------------------

@contextmanager
def track_query_duration(org_id: str, strategy: str = "hybrid") -> Generator[None, None, None]:
    """Measure total RAG query duration and record outcome status."""
    start = time.perf_counter()
    status = "success"
    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start
        RAG_QUERY_DURATION_SECONDS.labels(
            org_id=org_id,
            strategy=strategy,
            status=status
        ).observe(duration)


@contextmanager
def track_retrieval_duration(org_id: str, strategy: str = "hybrid") -> Generator[None, None, None]:
    """Measure retrieval phase latency."""
    start = time.perf_counter()
    try:
        yield
    finally:
        duration = time.perf_counter() - start
        RAG_RETRIEVAL_DURATION_SECONDS.labels(
            org_id=org_id,
            strategy=strategy
        ).observe(duration)


@contextmanager
def track_generation_duration(org_id: str, model: str = "gemini-3.5-flash-lite") -> Generator[None, None, None]:
    """Measure LLM generation phase latency."""
    start = time.perf_counter()
    try:
        yield
    finally:
        duration = time.perf_counter() - start
        RAG_GENERATION_DURATION_SECONDS.labels(
            org_id=org_id,
            model=model
        ).observe(duration)


@contextmanager
def track_ingestion_stage(org_id: str, stage: str) -> Generator[None, None, None]:
    """Measure duration of a specific document ingestion step (parse, chunk, embed, index)."""
    start = time.perf_counter()
    status = "success"
    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start
        DOCUMENT_INGESTION_STAGE_DURATION_SECONDS.labels(
            org_id=org_id,
            stage=stage,
            status=status
        ).observe(duration)


def record_tokens(
    org_id: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0
) -> None:
    """Record prompt and completion token consumption."""
    if prompt_tokens > 0:
        RAG_TOKENS_TOTAL.labels(
            org_id=org_id,
            model=model,
            token_type="prompt"
        ).inc(prompt_tokens)
    if completion_tokens > 0:
        RAG_TOKENS_TOTAL.labels(
            org_id=org_id,
            model=model,
            token_type="completion"
        ).inc(completion_tokens)


def record_retrieved_chunks(org_id: str, strategy: str, count: int) -> None:
    """Record number of retrieved candidate chunks."""
    if count > 0:
        RAG_RETRIEVAL_CHUNKS_TOTAL.labels(
            org_id=org_id,
            strategy=strategy
        ).inc(count)


def record_eval_metric(org_id: str, metric_name: str, score: float) -> None:
    """Record evaluation metric distribution."""
    RAG_EVAL_METRIC_SCORE.labels(
        org_id=org_id,
        metric_name=metric_name
    ).observe(max(0.0, min(1.0, score)))
