"""
Conversation Service.
Manages threads, message retrieval, and user feedback submission.
"""

from __future__ import annotations

import structlog

from app.core.exceptions import NotFoundError
from app.modules.conversations.repository import (
    ConversationRepository,
    FeedbackRepository,
    MessageRepository,
)
from app.shared.models.chat import Conversation, Feedback, Message

logger = structlog.get_logger(__name__)


class ConversationService:
    """Business logic for conversation thread lifecycle and user feedback."""

    def __init__(
        self,
        conversation_repo: ConversationRepository,
        message_repo: MessageRepository,
        feedback_repo: FeedbackRepository,
    ) -> None:
        self._conversations = conversation_repo
        self._messages = message_repo
        self._feedback = feedback_repo

    async def create_conversation(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        title: str = "New Conversation",
    ) -> Conversation:
        return await self._conversations.create_conversation(
            org_id=org_id,
            user_id=user_id,
            kb_id=kb_id,
            title=title,
        )

    async def list_conversations(
        self,
        org_id: str,
        user_id: str,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Conversation]:
        return await self._conversations.list_by_user(
            org_id=org_id,
            user_id=user_id,
            skip=skip,
            limit=limit,
        )

    async def get_conversation_with_messages(
        self,
        conv_id: str,
        org_id: str,
    ) -> tuple[Conversation, list[Message]]:
        conv = await self._conversations.find_by_id_and_org(conv_id, org_id)
        if not conv:
            raise NotFoundError("Conversation", conv_id)

        messages = await self._messages.list_by_conversation(conv_id, org_id)
        return conv, messages

    async def delete_conversation(self, conv_id: str, org_id: str) -> bool:
        conv = await self._conversations.find_by_id_and_org(conv_id, org_id)
        if not conv:
            raise NotFoundError("Conversation", conv_id)
        return await self._conversations.soft_delete(conv_id, org_id)

    async def submit_feedback(
        self,
        org_id: str,
        user_id: str,
        conv_id: str,
        message_id: str,
        rating: int,
        comment: str | None = None,
    ) -> Feedback:
        conv = await self._conversations.find_by_id_and_org(conv_id, org_id)
        if not conv:
            raise NotFoundError("Conversation", conv_id)

        msg = await self._messages.find_one({"_id": message_id, "conversation_id": conv_id, "org_id": org_id})
        if not msg:
            raise NotFoundError("Message", message_id)

        return await self._feedback.create_feedback(
            org_id=org_id,
            user_id=user_id,
            conversation_id=conv_id,
            message_id=message_id,
            rating=rating,
            comment=comment,
        )
