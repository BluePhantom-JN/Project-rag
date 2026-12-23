"""
Pydantic API schemas for Knowledge Bases.
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field

from app.core.constants import ChunkingStrategy, RetrievalStrategy


class ChunkingConfigSchema(BaseModel):
    strategy: ChunkingStrategy = ChunkingStrategy.RECURSIVE
    chunk_size: int = Field(default=512, ge=64, le=4096)
    chunk_overlap: int = Field(default=64, ge=0, le=1024)


class RetrievalConfigSchema(BaseModel):
    strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    top_k: int = Field(default=5, ge=1, le=50)
    score_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    hybrid_dense_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    hybrid_sparse_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    rerank_enabled: bool = False
    rerank_model: str = "gemini-rerank"


class KBCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    embedding_model: str = Field(default="gemini-embedding-001")
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    chunking_config: ChunkingConfigSchema = Field(default_factory=ChunkingConfigSchema)
    retrieval_config: RetrievalConfigSchema = Field(default_factory=RetrievalConfigSchema)


class KBUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    chunking_config: ChunkingConfigSchema | None = None
    retrieval_config: RetrievalConfigSchema | None = None


class KBOut(BaseModel):
    id: str
    org_id: str
    name: str
    description: str
    embedding_model: str
    embedding_dimensions: int
    chunking_config: ChunkingConfigSchema
    retrieval_config: RetrievalConfigSchema
    document_count: int
    total_chunks: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
