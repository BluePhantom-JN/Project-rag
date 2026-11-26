"""
API schemas for Agentic RAG endpoints.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.modules.agents.schemas import QueryIntent, ToolDefinition


class RouteQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)


class RouteQueryResponse(BaseModel):
    intent: QueryIntent
    confidence: float
    reasoning: str
    suggested_tool: Optional[str] = None


class AgentChatRequest(BaseModel):
    kb_id: str = Field(..., description="Target knowledge base ID")
    query: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    top_k: Optional[int] = Field(default=5, ge=1, le=20)
    strategy: Optional[str] = None
    rerank: Optional[bool] = None
    stream: bool = False


class AgentChatResponse(BaseModel):
    answer: str
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    routing: Dict[str, Any] = Field(default_factory=dict)
    crag: Dict[str, Any] = Field(default_factory=dict)
    tool_execution: Optional[Dict[str, Any]] = None


class ExecuteToolRequest(BaseModel):
    parameters: Dict[str, Any] = Field(default_factory=dict)


class ToolListResponse(BaseModel):
    tools: List[ToolDefinition]
