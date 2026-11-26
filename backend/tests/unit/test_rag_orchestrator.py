"""
Unit tests for RAG Pipeline Orchestrator.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.modules.rag.generator import MockLLMGenerator
from app.modules.rag.orchestrator import RAGOrchestrator
from app.modules.retrieval.interface import ScoredChunk
from app.shared.models.chat import Conversation, Message


class TestRAGOrchestrator:
    @pytest.fixture
    def mock_retrieval(self) -> MagicMock:
        service = MagicMock()
        chunk = ScoredChunk(
            chunk_id="chunk-123",
            doc_id="doc-456",
            kb_id="kb-1",
            org_id="org-1",
            content="Enterprise platform guidelines indicate 99.9% availability.",
            score=0.95,
            page_number=1,
            section_heading="SLA",
            metadata={"file_name": "sla.pdf"},
        )
        service.retrieve = AsyncMock(return_value=[chunk])
        return service

    @pytest.fixture
    def mock_conv_repo(self) -> MagicMock:
        repo = MagicMock()
        conv = Conversation(
            id="conv-1",
            org_id="org-1",
            user_id="user-1",
            kb_id="kb-1",
            title="New Conversation",
        )
        repo.find_by_id_and_org = AsyncMock(return_value=conv)
        repo.touch = AsyncMock()
        repo.update_title = AsyncMock()
        return repo

    @pytest.fixture
    def mock_msg_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.get_recent_history = AsyncMock(return_value=[])
        repo.create_message = AsyncMock()
        return repo

    @pytest.fixture
    def mock_generator(self) -> MockLLMGenerator:
        return MockLLMGenerator(
            response_text="The SLA specifies 99.9% platform availability [SOURCE_1]."
        )

    @pytest.mark.asyncio
    async def test_stream_rag_response_events(
        self,
        mock_retrieval: MagicMock,
        mock_conv_repo: MagicMock,
        mock_msg_repo: MagicMock,
        mock_generator: MockLLMGenerator,
    ) -> None:
        orchestrator = RAGOrchestrator(
            retrieval_service=mock_retrieval,
            conversation_repo=mock_conv_repo,
            message_repo=mock_msg_repo,
            generator=mock_generator,
        )

        events: list[dict] = []
        async for event in orchestrator.stream_rag_response(
            org_id="org-1",
            user_id="user-1",
            conversation_id="conv-1",
            kb_id="kb-1",
            user_query="What is the platform SLA?",
        ):
            events.append(event)

        event_types = [e["event"] for e in events]
        assert "token" in event_types
        assert "citations" in event_types
        assert "metadata" in event_types
        assert "done" in event_types

        # Verify token accumulation
        token_events = [e for e in events if e["event"] == "token"]
        full_text = "".join(e["data"]["content"] for e in token_events)
        assert "99.9%" in full_text
        assert "[SOURCE_1]" in full_text

        # Verify citations event
        citation_event = next(e for e in events if e["event"] == "citations")
        citations = citation_event["data"]["citations"]
        assert len(citations) == 1
        assert citations[0]["chunk_id"] == "chunk-123"
        assert citations[0]["file_name"] == "sla.pdf"

        # Verify metadata event
        meta_event = next(e for e in events if e["event"] == "metadata")
        meta = meta_event["data"]
        assert meta["chunks_retrieved"] == 1
        assert meta["sources_used"] == 1
        assert "retrieval_ms" in meta

        # Verify messages persisted to MongoDB
        assert mock_msg_repo.create_message.await_count == 2
        # Verify conversation title updated from 'New Conversation'
        mock_conv_repo.update_title.assert_awaited_once()
