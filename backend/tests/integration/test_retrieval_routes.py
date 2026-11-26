"""
Integration tests for Retrieval API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.api.v1.dependencies.retrieval import get_retrieval_service
from app.core.constants import UserRole
from app.main import create_app
from app.modules.retrieval.interface import ScoredChunk


@pytest.fixture
def mock_retrieval_svc():
    return AsyncMock()


@pytest.fixture
def app(mock_retrieval_svc):
    app_instance = create_app()
    app_instance.dependency_overrides[get_retrieval_service] = lambda: mock_retrieval_svc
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


class TestRetrievalRoutes:
    @pytest.mark.asyncio
    async def test_retrieve_from_kb_success(
        self, client: AsyncClient, mock_retrieval_svc: AsyncMock
    ) -> None:
        chunk = ScoredChunk(
            chunk_id="chunk-1",
            doc_id="doc-1",
            kb_id="kb_test123",
            org_id="org_test123",
            content="Sample retrieved document chunk",
            score=0.92,
            dense_score=0.92,
            sparse_score=None,
            chunk_index=0,
            page_number=1,
            token_count=15,
        )
        mock_retrieval_svc.retrieve.return_value = [chunk]

        response = await client.post(
            "/api/v1/retrieval/kb/kb_test123",
            json={"query": "test query", "top_k": 3},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        data = body["data"]
        assert data["query"] == "test query"
        assert data["total_results"] == 1
        assert data["results"][0]["chunk_id"] == "chunk-1"
        assert data["results"][0]["score"] == 0.92

    @pytest.mark.asyncio
    async def test_kb_retrieve_subresource_endpoint(
        self, client: AsyncClient, mock_retrieval_svc: AsyncMock
    ) -> None:
        mock_retrieval_svc.retrieve.return_value = []

        response = await client.post(
            "/api/v1/knowledge-bases/kb_test123/retrieve",
            json={"query": "platform architecture"},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["total_results"] == 0

    @pytest.mark.asyncio
    async def test_dense_search_playground(
        self, client: AsyncClient, mock_retrieval_svc: AsyncMock
    ) -> None:
        mock_retrieval_svc.retrieve.return_value = []

        response = await client.post(
            "/api/v1/retrieval/search?kb_id=kb_test123",
            json={"query": "semantic query"},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["strategy"] == "dense"

    @pytest.mark.asyncio
    async def test_hybrid_search_playground(
        self, client: AsyncClient, mock_retrieval_svc: AsyncMock
    ) -> None:
        mock_retrieval_svc.retrieve.return_value = []

        response = await client.post(
            "/api/v1/retrieval/hybrid-search?kb_id=kb_test123",
            json={"query": "hybrid query", "rerank": True},
            headers={"X-Organization-ID": "org_test123"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["strategy"] == "hybrid"
        assert body["data"]["reranked"] is True
