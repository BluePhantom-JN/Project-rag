"""
Pydantic API schemas for Documents and Ingestion Jobs.
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel

from app.core.constants import DocumentStatus, FileType, IngestionStage


class DocumentOut(BaseModel):
    id: str
    org_id: str
    kb_id: str
    filename: str
    file_type: FileType
    file_size_bytes: int
    content_checksum: str
    uploaded_by_user_id: str
    processing_status: DocumentStatus
    processing_version: int
    total_pages: int | None = None
    total_chunks: int = 0
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class IngestionJobOut(BaseModel):
    id: str
    org_id: str
    kb_id: str
    doc_id: str
    correlation_id: str
    stage: IngestionStage
    status: DocumentStatus
    retry_count: int
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class DocumentUploadResponse(BaseModel):
    document: DocumentOut
    job: IngestionJobOut
