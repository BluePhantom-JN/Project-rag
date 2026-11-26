"""
Unit tests for Audit Service.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.modules.audit.models import AuditAction, AuditEvent
from app.modules.audit.service import AuditService


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log_event = AsyncMock(side_effect=lambda ev: ev)
    repo.query_logs = AsyncMock(return_value=[
        AuditEvent(
            id="evt-1",
            org_id="org-100",
            user_id="user-1",
            action=AuditAction.AUTH_LOGIN,
            status="success"
        )
    ])
    repo.count_logs = AsyncMock(return_value=1)
    return repo


@pytest.mark.asyncio
async def test_record_audit_event(mock_audit_repo):
    svc = AuditService(repo=mock_audit_repo)
    event = await svc.record_event(
        org_id="org-100",
        action=AuditAction.KB_CREATE,
        user_id="user-1",
        resource_type="knowledge_base",
        resource_id="kb-100",
        details={"name": "Engineering Docs"}
    )

    assert event.org_id == "org-100"
    assert event.action == AuditAction.KB_CREATE
    assert event.resource_id == "kb-100"
    mock_audit_repo.log_event.assert_called_once()


@pytest.mark.asyncio
async def test_query_audit_logs(mock_audit_repo):
    svc = AuditService(repo=mock_audit_repo)
    items, total = await svc.query_audit_logs(org_id="org-100", page=1, page_size=10)

    assert total == 1
    assert len(items) == 1
    assert items[0].id == "evt-1"
    assert items[0].action == AuditAction.AUTH_LOGIN
