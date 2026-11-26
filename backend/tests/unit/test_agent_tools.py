"""
Unit tests for Enterprise Agent Tools Framework.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.core.constants import DocumentStatus, FileType
from app.modules.agents.tools.document_stats import DocumentStatsTool
from app.modules.agents.tools.evaluation_stats import EvaluationStatsTool
from app.modules.agents.tools.registry import ToolRegistry
from app.shared.models.document import Document
from app.shared.models.evaluation import EvaluationRun
from app.shared.models.knowledge_base import KnowledgeBase


@pytest.fixture
def mock_kb():
    return KnowledgeBase(
        id="kb-100",
        org_id="org-100",
        name="Engineering Docs",
        embedding_model="text-embedding-004",
        embedding_dimensions=768,
    )


@pytest.fixture
def mock_doc():
    return Document(
        id="doc-100",
        org_id="org-100",
        kb_id="kb-100",
        filename="system_design.pdf",
        file_type=FileType.PDF,
        file_size_bytes=2048576,
        content_checksum="abc",
        s3_storage_key="k1",
        uploaded_by_user_id="u1",
        processing_status=DocumentStatus.INDEXED,
        total_chunks=15,
    )


@pytest.mark.asyncio
async def test_tool_registry():
    registry = ToolRegistry()
    mock_tool = MagicMock()
    mock_tool.name = "test_tool"
    mock_tool.get_definition.return_value = MagicMock(name="test_tool")

    registry.register(mock_tool)
    assert registry.get("test_tool") is mock_tool
    assert len(registry.list_definitions()) == 1

    # Missing tool execution
    res = await registry.execute("non_existent", {}, {})
    assert not res.success
    assert "not found" in res.error


@pytest.mark.asyncio
async def test_document_stats_tool_success(mock_kb, mock_doc):
    doc_repo = MagicMock()
    doc_repo.find_by_kb = AsyncMock(return_value=[mock_doc])

    kb_repo = MagicMock()
    kb_repo.find_by_id_and_org = AsyncMock(return_value=mock_kb)

    tool = DocumentStatsTool(doc_repo=doc_repo, kb_repo=kb_repo)
    result = await tool.execute(
        params={"kb_id": "kb-100"},
        context={"org_id": "org-100"}
    )

    assert result.success
    assert result.tool_name == "document_stats"
    assert result.output["total_documents"] == 1
    assert result.output["total_chunks"] == 15
    assert result.output["kb_name"] == "Engineering Docs"


@pytest.mark.asyncio
async def test_evaluation_stats_tool_success():
    from datetime import datetime, timezone
    from app.shared.models.evaluation import EvaluationRunStatus
    now = datetime.now(timezone.utc)
    eval_run = EvaluationRun(
        run_id="run-100",
        org_id="org-100",
        kb_id="kb-100",
        name="Nightly Benchmark",
        total_samples=10,
        pass_rate=0.9,
        status=EvaluationRunStatus.COMPLETED,
        created_at=now,
        completed_at=now,
        aggregate_scores={"faithfulness": 0.95, "answer_relevance": 0.88}
    )

    eval_repo = MagicMock()
    eval_repo.find_by_org = AsyncMock(return_value=[eval_run])

    tool = EvaluationStatsTool(eval_repo=eval_repo)
    result = await tool.execute(
        params={"limit": 3},
        context={"org_id": "org-100", "kb_id": "kb-100"}
    )

    assert result.success
    assert result.tool_name == "evaluation_stats"
    assert result.output["total_runs_analyzed"] == 1
    assert result.output["average_pass_rate"] == 0.9
    assert result.output["aggregate_metrics"]["faithfulness"] == 0.95
