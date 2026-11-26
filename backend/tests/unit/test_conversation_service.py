"""
Unit tests for ConversationService.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.core.exceptions import NotFoundError
from app.modules.conversations.service import ConversationService
from app.shared.models.chat import Conversation, Feedback, Message


class TestConversationService:
    @pytest.fixture
    def mock_conv_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.create_conversation = AsyncMock()
        repo.find_by_id_and_org = AsyncMock()
        repo.list_by_user = AsyncMock()
        repo.soft_delete = AsyncMock(return_value=True)
        return repo

    @pytest.fixture
    def mock_msg_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.list_by_conversation = AsyncMock()
        repo.find_one = AsyncMock()
        return repo

    @pytest.fixture
    def mock_feedback_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.create_feedback = AsyncMock()
        return repo

    @pytest.fixture
    def service(
        self,
        mock_conv_repo: MagicMock,
        mock_msg_repo: MagicMock,
        mock_feedback_repo: MagicMock,
    ) -> ConversationService:
        return ConversationService(
            conversation_repo=mock_conv_repo,
            message_repo=mock_msg_repo,
            feedback_repo=mock_feedback_repo,
        )

    @pytest.mark.asyncio
    async def test_create_conversation(
        self, service: ConversationService, mock_conv_repo: MagicMock
    ) -> None:
        conv = Conversation(
            id="c1",
            org_id="o1",
            user_id="u1",
            kb_id="k1",
            title="Finance Thread",
        )
        mock_conv_repo.create_conversation.return_value = conv

        result = await service.create_conversation(
            org_id="o1", user_id="u1", kb_id="k1", title="Finance Thread"
        )
        assert result.id == "c1"
        assert result.title == "Finance Thread"

    @pytest.mark.asyncio
    async def test_get_conversation_with_messages(
        self,
        service: ConversationService,
        mock_conv_repo: MagicMock,
        mock_msg_repo: MagicMock,
    ) -> None:
        conv = Conversation(
            id="c1",
            org_id="o1",
            user_id="u1",
            kb_id="k1",
        )
        mock_conv_repo.find_by_id_and_org.return_value = conv
        mock_msg_repo.list_by_conversation.return_value = []

        c, msgs = await service.get_conversation_with_messages("c1", "o1")
        assert c.id == "c1"
        assert msgs == []

    @pytest.mark.asyncio
    async def test_get_missing_conversation_raises_error(
        self, service: ConversationService, mock_conv_repo: MagicMock
    ) -> None:
        mock_conv_repo.find_by_id_and_org.return_value = None
        with pytest.raises(NotFoundError, match="Conversation"):
            await service.get_conversation_with_messages("missing", "o1")

    @pytest.mark.asyncio
    async def test_submit_feedback_success(
        self,
        service: ConversationService,
        mock_conv_repo: MagicMock,
        mock_msg_repo: MagicMock,
        mock_feedback_repo: MagicMock,
    ) -> None:
        conv = Conversation(id="c1", org_id="o1", user_id="u1", kb_id="k1")
        msg = Message(id="m1", conversation_id="c1", org_id="o1", user_id="u1", role="assistant", content="test")
        fb = Feedback(id="fb1", org_id="o1", user_id="u1", conversation_id="c1", message_id="m1", rating=1)

        mock_conv_repo.find_by_id_and_org.return_value = conv
        mock_msg_repo.find_one.return_value = msg
        mock_feedback_repo.create_feedback.return_value = fb

        result = await service.submit_feedback(
            org_id="o1",
            user_id="u1",
            conv_id="c1",
            message_id="m1",
            rating=1,
            comment="Great answer",
        )
        assert result.rating == 1
