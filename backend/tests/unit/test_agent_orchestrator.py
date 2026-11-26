"""
Unit tests for Agent Orchestrator.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.modules.agents.orchestrator import AgentOrchestrator
from app.modules.agents.schemas import QueryIntent, RoutingDecision
from app.modules.rag.generator import MockLLMGenerator


@pytest.fixture
def mock_retrieval():
    service = MagicMock()
    service.retrieve = AsyncMock(return_value=[])
    return service


@pytest.fixture
def mock_router():
    router = MagicMock()
    router.classify_and_route = AsyncMock(
        return_value=RoutingDecision(
            intent=QueryIntent.DIRECT_CONVERSATION,
            confidence=0.98,
            reasoning="Direct greeting"
        )
    )
    return router


@pytest.fixture
def orchestrator(mock_retrieval, mock_router):
    return AgentOrchestrator(
        retrieval_service=mock_retrieval,
        router=mock_router,
        generator=MockLLMGenerator(),
        conversation_repo=MagicMock(),
        message_repo=MagicMock(),
    )


@pytest.mark.asyncio
async def test_orchestrator_direct_conversation_execution(orchestrator):
    result = await orchestrator.execute(
        org_id="org-1",
        user_id="user-1",
        kb_id="kb-1",
        user_query="Hello EKIP assistant!"
    )

    assert result["answer"] != ""
    assert result["routing"]["intent"] == QueryIntent.DIRECT_CONVERSATION.value
    assert result["metadata"]["bypassed_retrieval"] is True


@pytest.mark.asyncio
async def test_orchestrator_streaming_events(orchestrator):
    events = []
    async for evt in orchestrator.stream_agent_response(
        org_id="org-1",
        user_id="user-1",
        kb_id="kb-1",
        user_query="Hi there!"
    ):
        events.append(evt)

    event_types = [e["event"] for e in events]
    assert "routing_start" in event_types
    assert "routing_decision" in event_types
    assert "token" in event_types
    assert "done" in event_types
