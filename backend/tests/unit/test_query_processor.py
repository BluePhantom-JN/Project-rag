"""
Unit tests for QueryProcessor and Query Rewriting.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.modules.rag.query_processor import QueryProcessor
from app.shared.models.chat import Message


def make_msg(role: str, content: str) -> Message:
    return Message(
        id="m1",
        conversation_id="conv-1",
        org_id="org-1",
        user_id="user-1",
        role=role,
        content=content,
    )


class TestQueryProcessor:
    def test_clean_query(self) -> None:
        processor = QueryProcessor()
        raw = "   What   is the \x00 enterprise   \t\n policy?   "
        cleaned = processor.clean_query(raw)
        assert cleaned == "What is the enterprise policy?"

    def test_standalone_query_without_history_returns_original(self) -> None:
        processor = QueryProcessor()
        query = "What is the capital expenditure limit for 2026?"
        assert processor.is_follow_up_likely(query) is False

    @pytest.mark.asyncio
    async def test_rewrite_standalone_with_empty_history(self) -> None:
        processor = QueryProcessor()
        result = await processor.rewrite_query("Tell me about compliance", history=[])
        assert result == "Tell me about compliance"

    @pytest.mark.asyncio
    async def test_rewrite_conversational_follow_up(self) -> None:
        processor = QueryProcessor(api_key="test-key")

        history = [
            make_msg("user", "Tell me about the new parental leave policy."),
            make_msg("assistant", "The parental leave policy offers 16 weeks of paid time off."),
        ]

        mock_response = MagicMock(text="How many weeks of paid time off does the parental leave policy offer?")

        with patch.object(
            processor._client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            rewritten = await processor.rewrite_query("How many weeks is it?", history=history)
            assert rewritten == "How many weeks of paid time off does the parental leave policy offer?"

    @pytest.mark.asyncio
    async def test_rewrite_fallback_on_api_error(self) -> None:
        processor = QueryProcessor(api_key="test-key")
        history = [make_msg("user", "Tell me about Titan")]

        with patch.object(
            processor._client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=RuntimeError("Quota error"),
        ):
            fallback = await processor.rewrite_query("When was it started?", history=history)
            assert fallback == "When was it started?"
