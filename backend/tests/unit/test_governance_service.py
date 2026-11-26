"""
Unit tests for Governance Service.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.modules.governance.models import RetentionPolicy
from app.modules.governance.service import GovernanceService


@pytest.fixture
def mock_gov_repo():
    repo = MagicMock()
    policy = RetentionPolicy(
        id="pol-1",
        org_id="org-100",
        document_retention_days=180,
        soft_delete_retention_days=15,
    )
    repo.get_by_org = AsyncMock(return_value=policy)
    repo.upsert_policy = AsyncMock(side_effect=lambda p: p)
    return repo


@pytest.fixture
def mock_audit_service():
    audit = MagicMock()
    audit.record_event = AsyncMock()
    return audit


@pytest.mark.asyncio
async def test_get_policy(mock_gov_repo, mock_audit_service):
    svc = GovernanceService(gov_repo=mock_gov_repo, audit_service=mock_audit_service)
    policy = await svc.get_policy("org-100")

    assert policy.org_id == "org-100"
    assert policy.document_retention_days == 180


@pytest.mark.asyncio
async def test_update_policy(mock_gov_repo, mock_audit_service):
    svc = GovernanceService(gov_repo=mock_gov_repo, audit_service=mock_audit_service)
    updated = await svc.update_policy("org-100", {"document_retention_days": 90, "auto_purge_enabled": True})

    assert updated.document_retention_days == 90
    assert updated.auto_purge_enabled is True
    mock_audit_service.record_event.assert_called_once()
