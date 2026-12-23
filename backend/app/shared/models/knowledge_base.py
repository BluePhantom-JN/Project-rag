"""
Domain models for Knowledge Bases.
Stored in the 'knowledge_bases' collection in MongoDB.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import ChunkingStrategy, RetrievalStrategy


class ChunkingConfig(BaseModel):
    """Chunking parameters applied during document ingestion."""
    strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    chunk_size: int = Field(default=512, ge=64, le=4096)
    chunk_overlap: int = Field(default=64, ge=0, le=1024)


class RetrievalConfig(BaseModel):
    """Retrieval parameters applied during queries against this KB."""
    strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    top_k: int = Field(default=5, ge=1, le=50)
    score_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    hybrid_dense_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    hybrid_sparse_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    rerank_enabled: bool = False
    rerank_model: str = "gemini-rerank"


class KnowledgeBase(BaseModel):
    """Knowledge base domain model."""
    id: str
    org_id: str
    name: str
    description: str = ""
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    chunking_config: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval_config: RetrievalConfig = Field(default_factory=RetrievalConfig)
    document_count: int = 0
    total_chunks: int = 0
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: datetime | None = None

    @property
    def qdrant_collection(self) -> str:
        """Deterministic Qdrant collection name for this knowledge base."""
        return f"kb_{self.id}"
