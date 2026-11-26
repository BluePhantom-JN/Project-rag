"""
Integration tests for Agentic RAG API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.agents import get_agent_orchestrator, get_tool_registry
from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.core.constants import UserRole
from app.main import create_app
from app.modules.agents.orchestrator import AgentOrchestrator
from app.modules.agents.schemas import QueryIntent, RoutingDecision, ToolDefinition, ToolExecutionResult
from app.modules.agents.tools.registry import ToolRegistry


@pytest.fixture
def mock_orchestrator():
    orchestrator = MagicMock(spec=AgentOrchestrator)

    orchestrator.execute = AsyncMock(return_value={
        "answer": "This is a synthesized agentic answer.",
        "citations": [],
        "metadata": {"intent": "direct_conversation", "total_duration_ms": 12.5},
        "routing": {"intent": "direct_conversation", "confidence": 0.95},
        "crag": {},
        "tool_execution": None,
    })

    async def mock_stream(*args, **kwargs):
        yield {"event": "routing_start", "data": {"query": "hello"}}
        yield {"event": "token", "data": {"content": "Hello world!"}}
        yield {"event": "done", "data": {}}

    orchestrator.stream_agent_response = mock_stream
    return orchestrator


@pytest.fixture
def mock_tool_registry():
    registry = MagicMock(spec=ToolRegistry)
    registry.list_definitions.return_value = [
        ToolDefinition(name="document_stats", description="Document statistics"),
        ToolDefinition(name="evaluation_stats", description="Evaluation metrics"),
    ]
    registry.execute = AsyncMock(return_value=ToolExecutionResult(
        tool_name="document_stats",
        success=False,
        output=None,
        error="Knowledge base 'non-existent-kb' not found."
    ))
    return registry


@pytest.fixture
def app(mock_orchestrator, mock_tool_registry):
    app_instance = create_app()
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_agent_test",
        email="agent@example.com",
        org_id="org_test123",
        role=UserRole.ORG_ADMIN,
    )
    app_instance.dependency_overrides[get_agent_orchestrator] = lambda: mock_orchestrator
    app_instance.dependency_overrides[get_tool_registry] = lambda: mock_tool_registry
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_agent_route_endpoint(client: AsyncClient):
    res = await client.post(
        "/api/v1/agents/route",
        json={"query": "Hello, how are you today?"},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["intent"] == "direct_conversation"
    assert data["confidence"] >= 0.9


@pytest.mark.asyncio
async def test_agent_list_tools_endpoint(client: AsyncClient):
    res = await client.get("/api/v1/agents/tools")
    assert res.status_code == 200
    data = res.json()["data"]
    tools = data["tools"]
    tool_names = [t["name"] for t in tools]
    assert "document_stats" in tool_names
    assert "evaluation_stats" in tool_names


@pytest.mark.asyncio
async def test_agent_execute_tool_endpoint(client: AsyncClient):
    res = await client.post(
        "/api/v1/agents/tools/document_stats/execute",
        json={"parameters": {"kb_id": "non-existent-kb"}},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert not data["success"]
    assert "not found" in data["error"]


@pytest.mark.asyncio
async def test_agent_chat_endpoint_non_streaming(client: AsyncClient):
    res = await client.post(
        "/api/v1/agents/chat",
        json={
            "kb_id": "kb-test-1",
            "query": "Hello there agent!",
            "stream": False,
        },
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert "answer" in data
    assert "routing" in data


@pytest.mark.asyncio
async def test_agent_chat_endpoint_streaming(client: AsyncClient):
    res = await client.post(
        "/api/v1/agents/chat",
        json={
            "kb_id": "kb-test-1",
            "query": "Hello there streaming agent!",
            "stream": True,
        },
    )
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    text = res.text
    assert "data: " in text
    assert '"event": "routing_start"' in text
    assert '"event": "done"' in text
