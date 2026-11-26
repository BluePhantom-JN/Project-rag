"""
Unit tests for QueryRouter and intent classification.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.modules.agents.router import QueryRouter
from app.modules.agents.schemas import QueryIntent


@pytest.fixture
def query_router():
    return QueryRouter(model_name="test-model")


@pytest.mark.asyncio
async def test_router_greeting_heuristic(query_router):
    decision = await query_router.classify_and_route("Hello there!")
    assert decision.intent == QueryIntent.DIRECT_CONVERSATION
    assert decision.confidence >= 0.95


@pytest.mark.asyncio
async def test_router_thanks_heuristic(query_router):
    decision = await query_router.classify_and_route("Thank you very much")
    assert decision.intent == QueryIntent.DIRECT_CONVERSATION
    assert decision.confidence >= 0.95


@pytest.mark.asyncio
async def test_router_document_stats_tool_heuristic(query_router):
    decision = await query_router.classify_and_route("How many documents are in the kb?")
    assert decision.intent == QueryIntent.TOOL_EXECUTION
    assert decision.suggested_tool == "document_stats"


@pytest.mark.asyncio
async def test_router_eval_stats_tool_heuristic(query_router):
    decision = await query_router.classify_and_route("Show me the latest evaluation score and pass rate")
    assert decision.intent == QueryIntent.TOOL_EXECUTION
    assert decision.suggested_tool == "evaluation_stats"


@pytest.mark.asyncio
async def test_router_llm_classification_knowledge(query_router):
    mock_response = MagicMock()
    mock_response.text = json.dumps({
        "intent": "knowledge_retrieval",
        "confidence": 0.92,
        "reasoning": "Inquires about internal company policy."
    })

    with patch.object(query_router.client.aio.models, "generate_content", new_callable=AsyncMock) as mock_gen:
        mock_gen.return_value = mock_response
        decision = await query_router.classify_and_route("What is our remote work expense policy?")

        assert decision.intent == QueryIntent.KNOWLEDGE_RETRIEVAL
        assert decision.confidence == 0.92
        assert "policy" in decision.reasoning


@pytest.mark.asyncio
async def test_router_llm_failure_fallback(query_router):
    with patch.object(query_router.client.aio.models, "generate_content", side_effect=RuntimeError("API Quota")):
        decision = await query_router.classify_and_route("Explain the microservices deployment architecture.")
        assert decision.intent == QueryIntent.KNOWLEDGE_RETRIEVAL
        assert decision.confidence == 0.7
