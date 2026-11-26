"""
FastAPI dependencies for Conversations and RAG Orchestration.
"""

from __future__ import annotations

from app.api.v1.dependencies.retrieval import get_retrieval_service
from app.core.config import get_settings
from app.modules.conversations.repository import (
    ConversationRepository,
    FeedbackRepository,
    MessageRepository,
)
from app.modules.conversations.service import ConversationService
from app.modules.rag.generator import LLMGenerator, MockLLMGenerator
from app.modules.rag.orchestrator import RAGOrchestrator


def get_conversation_service() -> ConversationService:
    return ConversationService(
        conversation_repo=ConversationRepository(),
        message_repo=MessageRepository(),
        feedback_repo=FeedbackRepository(),
    )


def get_rag_orchestrator() -> RAGOrchestrator:
    settings = get_settings()
    retrieval_svc = get_retrieval_service()
    generator = MockLLMGenerator() if settings.is_test else LLMGenerator()

    return RAGOrchestrator(
        retrieval_service=retrieval_svc,
        conversation_repo=ConversationRepository(),
        message_repo=MessageRepository(),
        generator=generator,
    )
