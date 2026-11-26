"""
FastAPI dependencies for Agentic RAG and Tool execution.
"""

from __future__ import annotations

from app.api.v1.dependencies.retrieval import get_retrieval_service
from app.core.config import get_settings
from app.modules.agents.crag import CRAGPipeline
from app.modules.agents.grader import RetrievalGrader
from app.modules.agents.orchestrator import AgentOrchestrator
from app.modules.agents.router import QueryRouter
from app.modules.agents.tools.document_stats import DocumentStatsTool
from app.modules.agents.tools.evaluation_stats import EvaluationStatsTool
from app.modules.agents.tools.registry import ToolRegistry
from app.modules.conversations.repository import ConversationRepository, MessageRepository
from app.modules.documents.repository import DocumentRepository
from app.modules.evaluation.repository import EvaluationRepository
from app.modules.knowledge_bases.repository import KBRepository
from app.modules.rag.generator import LLMGenerator, MockLLMGenerator


def get_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(DocumentStatsTool(doc_repo=DocumentRepository(), kb_repo=KBRepository()))
    registry.register(EvaluationStatsTool(eval_repo=EvaluationRepository()))
    return registry


def get_agent_orchestrator() -> AgentOrchestrator:
    settings = get_settings()
    retrieval_svc = get_retrieval_service()
    generator = MockLLMGenerator() if settings.is_test else LLMGenerator()
    tool_registry = get_tool_registry()

    router = QueryRouter()
    grader = RetrievalGrader()
    crag_pipeline = CRAGPipeline(grader=grader)

    return AgentOrchestrator(
        retrieval_service=retrieval_svc,
        router=router,
        crag_pipeline=crag_pipeline,
        tool_registry=tool_registry,
        generator=generator,
        conversation_repo=ConversationRepository(),
        message_repo=MessageRepository(),
    )
