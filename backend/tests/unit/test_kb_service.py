"""
Unit tests for KBService.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest

from app.core.exceptions import NotFoundError
from app.modules.knowledge_bases.service import KBService
from app.shared.models.knowledge_base import ChunkingConfig, KnowledgeBase, RetrievalConfig


@pytest.fixture
def mock_kb_repo():
    return AsyncMock()


@pytest.fixture
def mock_audit():
    return AsyncMock()


@pytest.fixture
def kb_service(mock_kb_repo, mock_audit):
    return KBService(kb_repo=mock_kb_repo, audit=mock_audit)


def _make_dummy_kb(kb_id: str = "kb_123", org_id: str = "org_123") -> KnowledgeBase:
    return KnowledgeBase(
        id=kb_id,
        org_id=org_id,
        name="Engineering Docs",
        description="Docs and RFCs",
    )


class TestKBService:
    @pytest.mark.asyncio
    async def test_create_kb(self, kb_service, mock_kb_repo, mock_audit):
        dummy_kb = _make_dummy_kb()
        mock_kb_repo.create_kb.return_value = dummy_kb

        kb = await kb_service.create_kb(
            org_id="org_123",
            user_id="usr_123",
            name="Engineering Docs",
            description="Docs and RFCs",
        )

        assert kb.id == "kb_123"
        mock_kb_repo.create_kb.assert_awaited_once()
        mock_audit.log.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_get_kb_not_found_raises(self, kb_service, mock_kb_repo):
        mock_kb_repo.find_by_id_and_org.return_value = None

        with pytest.raises(NotFoundError):
            await kb_service.get_kb("nonexistent", "org_123")

    @pytest.mark.asyncio
    async def test_list_kbs(self, kb_service, mock_kb_repo):
        dummy_kb = _make_dummy_kb()
        mock_kb_repo.find_by_org.return_value = [dummy_kb]
        mock_kb_repo.count_by_org.return_value = 1

        kbs, total = await kb_service.list_kbs("org_123")
        assert len(kbs) == 1
        assert total == 1

    @pytest.mark.asyncio
    async def test_delete_kb(self, kb_service, mock_kb_repo, mock_audit):
        dummy_kb = _make_dummy_kb()
        mock_kb_repo.find_by_id_and_org.return_value = dummy_kb
        mock_kb_repo.soft_delete.return_value = True

        await kb_service.delete_kb("kb_123", "org_123", "usr_123")
        mock_kb_repo.soft_delete.assert_awaited_once_with("kb_123", "org_123")
        mock_audit.log.assert_awaited_once()
