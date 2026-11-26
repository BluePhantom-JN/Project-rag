"""
Integration tests for Chat & Conversation API routes with streaming.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.api.v1.dependencies.chat import get_conversation_service, get_rag_orchestrator
from app.core.constants import UserRole
from app.main import create_app
from app.shared.models.chat import Conversation, Feedback, Message


@pytest.fixture
def mock_conv_svc():
    return AsyncMock()


@pytest.fixture
def mock_orchestrator():
    orchestrator = AsyncMock()

    async def _mock_stream(*args, **kwargs):
        yield {"event": "token", "data": {"content": "Hello "}}
        yield {"event": "token", "data": {"content": "world"}}
        yield {"event": "citations", "data": {"citations": []}}
        yield {"event": "metadata", "data": {"retrieval_ms": 10.0}}
        yield {"event": "done", "data": {}}

    orchestrator.stream_rag_response = _mock_stream
    return orchestrator


@pytest.fixture
def app(mock_conv_svc, mock_orchestrator):
    app_instance = create_app()
    app_instance.dependency_overrides[get_conversation_service] = lambda: mock_conv_svc
    app_instance.dependency_overrides[get_rag_orchestrator] = lambda: mock_orchestrator
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_test",
        email="test@example.com",
        org_id="org_test123",
        role=UserRole.VIEWER,
    )
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


class TestChatRoutes:
    @pytest.mark.asyncio
    async def test_create_conversation(
        self, client: AsyncClient, mock_conv_svc: AsyncMock
    ) -> None:
        conv = Conversation(
            id="conv_1",
            org_id="org_test123",
            user_id="usr_test",
            kb_id="kb_1",
            title="HR Inquiries",
        )
        mock_conv_svc.create_conversation.return_value = conv

        response = await client.post(
            "/api/v1/chat/conversations",
            json={"kb_id": "kb_1", "title": "HR Inquiries"},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["success"] is True
        assert body["data"]["id"] == "conv_1"
        assert body["data"]["title"] == "HR Inquiries"

    @pytest.mark.asyncio
    async def test_list_conversations(
        self, client: AsyncClient, mock_conv_svc: AsyncMock
    ) -> None:
        mock_conv_svc.list_conversations.return_value = [
            Conversation(id="c1", org_id="org_test123", user_id="usr_test", kb_id="kb_1")
        ]

        response = await client.get(
            "/api/v1/chat/conversations",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert len(body["data"]) == 1
        assert body["data"][0]["id"] == "c1"

    @pytest.mark.asyncio
    async def test_get_conversation_detail(
        self, client: AsyncClient, mock_conv_svc: AsyncMock
    ) -> None:
        conv = Conversation(id="c1", org_id="org_test123", user_id="usr_test", kb_id="kb_1")
        msg = Message(id="m1", conversation_id="c1", org_id="org_test123", user_id="usr_test", role="user", content="Hi")
        mock_conv_svc.get_conversation_with_messages.return_value = (conv, [msg])

        response = await client.get(
            "/api/v1/chat/conversations/c1",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["conversation"]["id"] == "c1"
        assert len(body["data"]["messages"]) == 1

    @pytest.mark.asyncio
    async def test_delete_conversation(
        self, client: AsyncClient, mock_conv_svc: AsyncMock
    ) -> None:
        mock_conv_svc.delete_conversation.return_value = True

        response = await client.delete(
            "/api/v1/chat/conversations/c1",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert "deleted successfully" in body["data"]["message"]

    @pytest.mark.asyncio
    async def test_send_message_stream(
        self, client: AsyncClient, mock_conv_svc: AsyncMock, mock_orchestrator: AsyncMock
    ) -> None:
        conv = Conversation(id="c1", org_id="org_test123", user_id="usr_test", kb_id="kb_1")
        mock_conv_svc.get_conversation_with_messages.return_value = (conv, [])

        response = await client.post(
            "/api/v1/chat/conversations/c1/messages",
            json={"content": "What is the policy?"},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        body_text = response.text
        assert "event: token" in body_text
        assert "event: citations" in body_text
        assert "event: done" in body_text

    @pytest.mark.asyncio
    async def test_submit_feedback(
        self, client: AsyncClient, mock_conv_svc: AsyncMock
    ) -> None:
        fb = Feedback(
            id="fb1",
            org_id="org_test123",
            user_id="usr_test",
            conversation_id="c1",
            message_id="m1",
            rating=1,
            comment="Helpful",
        )
        mock_conv_svc.submit_feedback.return_value = fb

        response = await client.post(
            "/api/v1/chat/conversations/c1/messages/m1/feedback",
            json={"rating": 1, "comment": "Helpful"},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["data"]["rating"] == 1
