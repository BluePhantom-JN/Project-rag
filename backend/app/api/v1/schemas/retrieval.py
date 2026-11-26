"""
Pydantic Schemas for Retrieval API Endpoints.
"""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class RetrievalQueryRequest(BaseModel):
    """Request payload for querying chunks from a knowledge base."""
    query: str = Field(..., min_length=1, max_length=1000, description="Natural language search query")
    strategy: Literal["dense", "sparse", "hybrid"] | None = Field(
        default=None, description="Retrieval strategy override (defaults to KB configuration)"
    )
    top_k: int | None = Field(default=None, ge=1, le=50, description="Number of results to return")
    similarity_threshold: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Minimum score threshold cut-off"
    )
    doc_ids: list[str] | None = Field(
        default=None, description="Optional filter to scope retrieval to specific document IDs"
    )
    rerank: bool | None = Field(
        default=None, description="Enable or disable second-stage cross-encoder reranking"
    )


class ScoredChunkResponse(BaseModel):
    """A single retrieved chunk with relevance scores and provenance metadata."""
    chunk_id: str
    doc_id: str
    kb_id: str
    content: str
    score: float
    dense_score: float | None = None
    sparse_score: float | None = None
    rerank_score: float | None = None
    chunk_index: int
    page_number: int | None = None
    section_heading: str | None = None
    token_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalQueryResponse(BaseModel):
    """Response containing retrieved candidates for a search query."""
    query: str
    kb_id: str
    strategy: str
    reranked: bool
    total_results: int
    results: list[ScoredChunkResponse]
