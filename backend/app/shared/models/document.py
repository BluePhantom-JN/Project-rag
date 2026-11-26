"""
Domain models for Documents, Chunks, and Ingestion Jobs.
Stored in MongoDB collections: 'documents', 'chunks', 'ingestion_jobs'.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import DocumentStatus, FileType, IngestionStage


class Document(BaseModel):
    """Document metadata domain model."""
    id: str
    org_id: str
    kb_id: str
    filename: str
    file_type: FileType
    file_size_bytes: int
    content_checksum: str
    s3_storage_key: str
    uploaded_by_user_id: str
    processing_status: DocumentStatus = DocumentStatus.UPLOADED
    processing_version: int = 1
    total_pages: int | None = None
    total_chunks: int = 0
    error_message: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: datetime | None = None


class Chunk(BaseModel):
    """Document chunk domain model stored in MongoDB."""
    id: str                               # Deterministic chunk ID
    org_id: str
    kb_id: str
    doc_id: str
    chunk_index: int
    content: str
    token_count: int
    page_number: int | None = None
    section_heading: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class IngestionJob(BaseModel):
    """Tracks asynchronous processing progress of a document."""
    id: str
    org_id: str
    kb_id: str
    doc_id: str
    correlation_id: str
    stage: IngestionStage = IngestionStage.PARSE
    status: DocumentStatus = DocumentStatus.UPLOADED
    retry_count: int = 0
    max_retries: int = 3
    error_message: str | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
