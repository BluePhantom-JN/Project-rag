"""
Integration tests for Knowledge Base API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import get_tenant_context_from_header
from app.api.v1.dependencies.ingestion import get_kb_service
from app.core.constants import UserRole
from app.main import create_app
from app.shared.models.knowledge_base import ChunkingConfig, KnowledgeBase, RetrievalConfig


@pytest.fixture
def mock_kb_svc():
    return AsyncMock()


@pytest.fixture
def app(mock_kb_svc):
    app_instance = create_app()
    app_instance.dependency_overrides[get_kb_service] = lambda: mock_kb_svc

    # Override tenant context dependency to simulate verified org_admin
    from app.api.v1.dependencies.auth import TenantContext
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_admin",
        email="admin@example.com",
        org_id="org_test123",
        role=UserRole.ORG_ADMIN,
    )
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


def _make_dummy_kb(kb_id: str = "kb_test123") -> KnowledgeBase:
    return KnowledgeBase(
        id=kb_id,
        org_id="org_test123",
        name="Platform Docs",
        description="Core specs",
    )


class TestKBRoutes:
    @pytest.mark.asyncio
    async def test_create_knowledge_base(self, client: AsyncClient, mock_kb_svc):
        mock_kb_svc.create_kb.return_value = _make_dummy_kb()

        resp = await client.post(
            "/api/v1/knowledge-bases",
            headers={"X-Organization-ID": "org_test123"},
            json={"name": "Platform Docs", "description": "Core specs"},
        )

        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["id"] == "kb_test123"
        assert data["name"] == "Platform Docs"

    @pytest.mark.asyncio
    async def test_list_knowledge_bases(self, client: AsyncClient, mock_kb_svc):
        mock_kb_svc.list_kbs.return_value = ([_make_dummy_kb()], 1)

        resp = await client.get(
            "/api/v1/knowledge-bases",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["name"] == "Platform Docs"

    @pytest.mark.asyncio
    async def test_get_knowledge_base(self, client: AsyncClient, mock_kb_svc):
        mock_kb_svc.get_kb.return_value = _make_dummy_kb()

        resp = await client.get(
            "/api/v1/knowledge-bases/kb_test123",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["id"] == "kb_test123"

    @pytest.mark.asyncio
    async def test_delete_knowledge_base(self, client: AsyncClient, mock_kb_svc):
        mock_kb_svc.delete_kb.return_value = None

        resp = await client.delete(
            "/api/v1/knowledge-bases/kb_test123",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        assert "deleted successfully" in resp.json()["data"]["message"]
