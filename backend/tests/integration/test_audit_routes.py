"""
Integration tests for Audit API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.api.v1.routes.audit import get_audit_service
from app.core.constants import UserRole
from app.main import create_app
from app.modules.audit.models import AuditAction, AuditEvent


@pytest.fixture
def mock_audit_service():
    svc = MagicMock()
    mock_event = AuditEvent(
        id="evt-100",
        org_id="org_audit_100",
        user_id="usr_audit_test",
        action=AuditAction.AUTH_LOGIN,
        status="success",
    )
    svc.query_audit_logs = AsyncMock(return_value=([mock_event], 1))
    return svc


@pytest.fixture
def app(mock_audit_service):
    app_instance = create_app()
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_audit_test",
        email="audit@example.com",
        org_id="org_audit_100",
        role=UserRole.ORG_ADMIN,
    )
    app_instance.dependency_overrides[get_audit_service] = lambda: mock_audit_service
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_get_audit_logs_authorized(client: AsyncClient):
    res = await client.get("/api/v1/audit/logs")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["action"] == AuditAction.AUTH_LOGIN
