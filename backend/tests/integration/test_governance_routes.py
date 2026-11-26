"""
Integration tests for Governance & Retention API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.api.v1.routes.governance import get_governance_service
from app.core.constants import UserRole
from app.main import create_app
from app.modules.governance.models import PurgeResult, RetentionPolicy


@pytest.fixture
def mock_gov_service():
    svc = MagicMock()
    policy = RetentionPolicy(
        id="pol-100",
        org_id="org_gov_100",
        name="Global Corp Policy",
        document_retention_days=180,
        soft_delete_retention_days=30,
    )
    svc.get_policy = AsyncMock(return_value=policy)
    svc.update_policy = AsyncMock(return_value=policy)
    svc.execute_retention_purge = AsyncMock(return_value=PurgeResult(
        purged_documents_count=2,
        purged_chunks_count=10,
        space_freed_bytes=1048576,
        details=["Purged doc 1", "Purged doc 2"]
    ))
    return svc


@pytest.fixture
def app(mock_gov_service):
    app_instance = create_app()
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_gov_test",
        email="governance@example.com",
        org_id="org_gov_100",
        role=UserRole.ORG_ADMIN,
    )
    app_instance.dependency_overrides[get_governance_service] = lambda: mock_gov_service
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_get_governance_policy(client: AsyncClient):
    res = await client.get("/api/v1/governance/policies")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["org_id"] == "org_gov_100"
    assert data["document_retention_days"] == 180


@pytest.mark.asyncio
async def test_update_governance_policy(client: AsyncClient):
    res = await client.put(
        "/api/v1/governance/policies",
        json={"document_retention_days": 90, "auto_purge_enabled": True},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["org_id"] == "org_gov_100"


@pytest.mark.asyncio
async def test_execute_retention_purge(client: AsyncClient):
    res = await client.post("/api/v1/governance/purge")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["purged_documents_count"] == 2
    assert data["purged_chunks_count"] == 10
