"""
Retrieval Interfaces & Domain Models.
Defines contracts for Dense, Sparse, and Hybrid vector retrieval strategies.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel, Field


class ScoredChunk(BaseModel):
    """
    Retrieved document chunk with similarity scores and lineage metadata.
    """
    chunk_id: str
    doc_id: str
    kb_id: str
    org_id: str
    content: str
    score: float
    dense_score: float | None = None
    sparse_score: float | None = None
    rerank_score: float | None = None
    chunk_index: int = 0
    page_number: int | None = None
    section_heading: str | None = None
    token_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalRequest(BaseModel):
    """
    Parameters governing a multi-tenant retrieval operation.
    """
    query: str
    kb_id: str
    org_id: str
    top_k: int = 10
    similarity_threshold: float = 0.0
    dense_weight: float = 1.0
    sparse_weight: float = 1.0
    doc_ids: list[str] | None = None
    filters: dict[str, Any] | None = None


class RetrievalStrategy(ABC):
    """Abstract retrieval strategy interface."""

    @abstractmethod
    async def retrieve(self, request: RetrievalRequest) -> list[ScoredChunk]:
        """Execute retrieval and return ranked scored chunks."""
        ...
