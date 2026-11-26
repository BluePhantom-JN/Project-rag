"""
Agentic RAG Extensions Package.

Provides autonomous query routing, Self-RAG relevance grading,
Corrective RAG (CRAG) self-healing, enterprise tool dispatch, and agent orchestration.
"""

from app.modules.agents.crag import CRAGPipeline
from app.modules.agents.grader import RetrievalGrader
from app.modules.agents.orchestrator import AgentOrchestrator
from app.modules.agents.router import QueryRouter
from app.modules.agents.schemas import (
    CRAGResult,
    GradedChunk,
    QueryIntent,
    RelevanceGrade,
    RoutingDecision,
    ToolDefinition,
    ToolExecutionResult,
)
from app.modules.agents.tools.base import BaseTool
from app.modules.agents.tools.document_stats import DocumentStatsTool
from app.modules.agents.tools.evaluation_stats import EvaluationStatsTool
from app.modules.agents.tools.registry import ToolRegistry

__all__ = [
    "AgentOrchestrator",
    "BaseTool",
    "CRAGPipeline",
    "CRAGResult",
    "DocumentStatsTool",
    "EvaluationStatsTool",
    "GradedChunk",
    "QueryIntent",
    "QueryRouter",
    "RelevanceGrade",
    "RetrievalGrader",
    "RoutingDecision",
    "ToolDefinition",
    "ToolExecutionResult",
    "ToolRegistry",
]
