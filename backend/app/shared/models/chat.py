"""
Chat, Conversation, Message, and Citation Domain Models.
Stored in MongoDB collections: 'conversations', 'messages', 'feedback'.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from pydantic import BaseModel, Field


class Citation(BaseModel):
    """
    Source attribution link connecting an answer statement to an underlying chunk.
    Verified strictly against retrieval metadata, never hallucinated by the LLM.
    """
    citation_index: int = Field(..., description="Index corresponding to [SOURCE_N] in answer text")
    chunk_id: str = Field(..., description="Deterministic ID of the source chunk in Qdrant")
    doc_id: str = Field(..., description="Document ID in MongoDB")
    file_name: str = Field(default="", description="Original file name")
    page_number: int | None = Field(default=None, description="Page number for PDF documents")
    section_heading: str | None = Field(default=None, description="Section header or title if available")
    snippet: str = Field(..., description="Excerpt from the source passage supporting the citation")
    score: float = Field(default=0.0, description="Relevance or retrieval score")


class Message(BaseModel):
    """A single turn in a conversation."""
    id: str
    conversation_id: str
    org_id: str
    user_id: str
    role: str = Field(..., description="'user', 'assistant', or 'system'")
    content: str
    citations: list[Citation] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Conversation(BaseModel):
    """A multi-turn conversation thread scoped to an organization and knowledge base."""
    id: str
    org_id: str
    user_id: str
    kb_id: str
    title: str = "New Conversation"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: datetime | None = None


class Feedback(BaseModel):
    """User feedback rating for an assistant response."""
    id: str
    org_id: str
    user_id: str
    conversation_id: str
    message_id: str
    rating: int = Field(..., ge=-1, le=1, description="1 for thumbs up, -1 for thumbs down")
    comment: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
