"""
Pydantic Schemas for Chat & Conversation API Endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    """Payload to create a new conversation thread."""
    kb_id: str = Field(..., description="Target knowledge base ID")
    title: str | None = Field(default="New Conversation", max_length=150)


class SendMessageRequest(BaseModel):
    """Payload to post a user question to a conversation."""
    content: str = Field(..., min_length=1, max_length=4000, description="User prompt or question")
    top_k: int | None = Field(default=None, ge=1, le=50, description="Max context chunks to retrieve")
    strategy: str | None = Field(default=None, description="Retrieval strategy: 'dense', 'sparse', 'hybrid'")
    rerank: bool | None = Field(default=None, description="Enable or disable cross-encoder reranking")


class CitationOut(BaseModel):
    """Source attribution payload."""
    citation_index: int
    chunk_id: str
    doc_id: str
    file_name: str
    page_number: int | None = None
    section_heading: str | None = None
    snippet: str
    score: float = 0.0


class MessageOut(BaseModel):
    """Message representation in conversation thread history."""
    id: str
    conversation_id: str
    role: str
    content: str
    citations: list[CitationOut] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationOut(BaseModel):
    """Summary of a conversation thread."""
    id: str
    org_id: str
    user_id: str
    kb_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    """Full conversation with message history."""
    conversation: ConversationOut
    messages: list[MessageOut]


class FeedbackRequest(BaseModel):
    """User feedback payload."""
    rating: int = Field(..., ge=-1, le=1, description="1 for like, -1 for dislike")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    """Feedback confirmation."""
    id: str
    message_id: str
    rating: int
    comment: str | None = None
    created_at: datetime
