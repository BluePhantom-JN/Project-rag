"""
Pydantic schemas for all Kafka event messages.

DESIGN: Why typed event schemas?
==================================
Kafka messages are just bytes — without enforcement, a producer could publish
a dict with a missing 'tenant_id' field and the consumer would fail silently
or raise a KeyError.

By defining Pydantic models for every event type, we get:
  1. Validation at publish time — missing fields are caught immediately
  2. IDE autocomplete and type safety in both producer and consumer code
  3. A versioned contract — changing an event requires updating the schema,
     making breaking changes visible

schema_version allows consumers to handle both old and new event formats
during a rolling deployment (producer updated before consumer, or vice versa).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class BaseEvent(BaseModel):
    """Fields required on every EKIP event."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    schema_version: str = "1.0"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str = Field(default_factory=lambda: str(uuid4()))

    # Tenant context — always present
    tenant_id: str              # = org_id
    knowledge_base_id: str
    document_id: str
    job_id: str

    # Retry tracking
    processing_version: int = 1
    retry_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class DocumentUploadedEvent(BaseEvent):
    """Published after a document file is stored in object storage."""
    event_type: str = "document.uploaded"

    class Payload(BaseModel):
        file_name: str
        file_type: str
        storage_path: str
        file_size_bytes: int
        content_checksum: str
        upload_user_id: str

    payload: Payload


class ChunkMetadataPayload(BaseModel):
    chunk_id: str
    chunk_index: int
    page_number: int | None = None
    token_count: int = 0
    content: str | None = None


class DocumentChunkedEvent(BaseEvent):
    """Published after a document is successfully parsed and chunked."""
    event_type: str = "document.chunked"

    class Payload(BaseModel):
        chunk_count: int
        chunking_strategy: str = "recursive"
        chunk_size: int = 512
        chunk_overlap: int = 64
        chunks: list[ChunkMetadataPayload] = Field(default_factory=list)

    payload: Payload


class DocumentIndexingCompletedEvent(BaseEvent):
    """Published after all chunks for a document are indexed in Qdrant."""
    event_type: str = "document.indexing.completed"

    class Payload(BaseModel):
        indexed_chunk_count: int
        collection_name: str

    payload: Payload


class DocumentProcessingFailedEvent(BaseEvent):
    """Published when any stage of document processing fails."""
    event_type: str = "document.processing.failed"

    class Payload(BaseModel):
        stage: str          # parse | chunk | embed | index
        error_message: str
        is_retryable: bool  # Guides the DLQ/retry strategy

    payload: Payload
