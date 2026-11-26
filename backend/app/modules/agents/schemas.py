"""
Data schemas and enumerations for Agentic RAG extensions.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.modules.retrieval.interface import ScoredChunk


class QueryIntent(StrEnum):
    """Categorized intent of a user prompt."""
    KNOWLEDGE_RETRIEVAL = "knowledge_retrieval"  # Query requires internal document search
    DIRECT_CONVERSATION = "direct_conversation"  # Chit-chat, pleasantries, formatting, no docs required
    SUMMARIZATION = "summarization"              # High-level summary of knowledge base or document set
    TOOL_EXECUTION = "tool_execution"            # Explicit instruction requiring an enterprise tool


class RoutingDecision(BaseModel):
    """Result of intent classification and routing."""
    intent: QueryIntent
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    reasoning: str = ""
    suggested_tool: Optional[str] = None


class RelevanceGrade(StrEnum):
    """Relevance classification of a retrieved chunk against the query."""
    RELEVANT = "relevant"
    AMBIGUOUS = "ambiguous"
    IRRELEVANT = "irrelevant"


class GradedChunk(BaseModel):
    """A scored chunk evaluated by Self-RAG relevance grader."""
    chunk: ScoredChunk
    grade: RelevanceGrade
    relevance_score: float = Field(ge=0.0, le=1.0, default=1.0)
    reasoning: str = ""


class CRAGResult(BaseModel):
    """Result of Corrective RAG evaluation and filtering."""
    query: str
    relevance_ratio: float = Field(ge=0.0, le=1.0, description="Ratio of relevant to total retrieved chunks")
    graded_chunks: List[GradedChunk] = Field(default_factory=list)
    filtered_chunks: List[ScoredChunk] = Field(default_factory=list)
    query_transformed: bool = False
    alternative_queries: List[str] = Field(default_factory=list)
    fallback_message: Optional[str] = None


class ToolParameter(BaseModel):
    name: str
    type: str
    description: str
    required: bool = True


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: List[ToolParameter] = Field(default_factory=list)


class ToolExecutionResult(BaseModel):
    tool_name: str
    success: bool
    output: Any
    error: Optional[str] = None
