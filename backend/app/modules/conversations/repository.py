"""
MongoDB Repositories for Conversations, Messages, and Feedback.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pymongo import ASCENDING, DESCENDING

from app.infrastructure.mongodb.base_repository import BaseRepository
from app.shared.models.chat import Citation, Conversation, Feedback, Message
from app.shared.utilities.ids import generate_id


class ConversationRepository(BaseRepository[Conversation]):
    """Data access for the 'conversations' collection."""

    def __init__(self) -> None:
        super().__init__("conversations", Conversation)

    async def create_conversation(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        title: str = "New Conversation",
    ) -> Conversation:
        conv_id = generate_id()
        now = datetime.now(UTC)
        record = {
            "_id": conv_id,
            "org_id": org_id,
            "user_id": user_id,
            "kb_id": kb_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        await self.collection.insert_one(record)
        return Conversation(
            id=conv_id,
            org_id=org_id,
            user_id=user_id,
            kb_id=kb_id,
            title=title,
            created_at=now,
            updated_at=now,
        )

    async def find_by_id_and_org(self, conv_id: str, org_id: str) -> Conversation | None:
        return await self.find_one({"_id": conv_id, "org_id": org_id, "deleted_at": None})

    async def list_by_user(
        self, org_id: str, user_id: str, skip: int = 0, limit: int = 50
    ) -> list[Conversation]:
        return await self.find_many(
            {"org_id": org_id, "user_id": user_id, "deleted_at": None},
            skip=skip,
            limit=limit,
            sort=[("updated_at", DESCENDING)],
        )

    async def update_title(self, conv_id: str, org_id: str, title: str) -> None:
        await self.collection.update_one(
            {"_id": conv_id, "org_id": org_id},
            {"$set": {"title": title, "updated_at": datetime.now(UTC)}},
        )

    async def touch(self, conv_id: str, org_id: str) -> None:
        """Update conversation updated_at timestamp."""
        await self.collection.update_one(
            {"_id": conv_id, "org_id": org_id},
            {"$set": {"updated_at": datetime.now(UTC)}},
        )

    async def soft_delete(self, conv_id: str, org_id: str) -> bool:
        result = await self.collection.update_one(
            {"_id": conv_id, "org_id": org_id, "deleted_at": None},
            {"$set": {"deleted_at": datetime.now(UTC)}},
        )
        return result.matched_count > 0


class MessageRepository(BaseRepository[Message]):
    """Data access for the 'messages' collection."""

    def __init__(self) -> None:
        super().__init__("messages", Message)

    async def create_message(
        self,
        conversation_id: str,
        org_id: str,
        user_id: str,
        role: str,
        content: str,
        citations: list[Citation] | None = None,
        retrieval_metadata: dict | None = None,
    ) -> Message:
        msg_id = generate_id()
        now = datetime.now(UTC)
        citations_data = [c.model_dump() for c in (citations or [])]
        record = {
            "_id": msg_id,
            "conversation_id": conversation_id,
            "org_id": org_id,
            "user_id": user_id,
            "role": role,
            "content": content,
            "citations": citations_data,
            "retrieval_metadata": retrieval_metadata or {},
            "created_at": now,
        }
        await self.collection.insert_one(record)
        return Message(
            id=msg_id,
            conversation_id=conversation_id,
            org_id=org_id,
            user_id=user_id,
            role=role,
            content=content,
            citations=citations or [],
            retrieval_metadata=retrieval_metadata or {},
            created_at=now,
        )

    async def list_by_conversation(
        self, conv_id: str, org_id: str, limit: int = 50
    ) -> list[Message]:
        return await self.find_many(
            {"conversation_id": conv_id, "org_id": org_id},
            limit=limit,
            sort=[("created_at", ASCENDING)],
        )

    async def get_recent_history(
        self, conv_id: str, org_id: str, limit: int = 10
    ) -> list[Message]:
        """Fetch latest messages in ascending chronological order for conversational memory."""
        recent_desc = await self.find_many(
            {"conversation_id": conv_id, "org_id": org_id},
            limit=limit,
            sort=[("created_at", DESCENDING)],
        )
        return list(reversed(recent_desc))


class FeedbackRepository(BaseRepository[Feedback]):
    """Data access for the 'feedback' collection."""

    def __init__(self) -> None:
        super().__init__("feedback", Feedback)

    async def create_feedback(
        self,
        org_id: str,
        user_id: str,
        conversation_id: str,
        message_id: str,
        rating: int,
        comment: str | None = None,
    ) -> Feedback:
        feedback_id = generate_id()
        now = datetime.now(UTC)
        record = {
            "_id": feedback_id,
            "org_id": org_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "message_id": message_id,
            "rating": rating,
            "comment": comment,
            "created_at": now,
        }
        await self.collection.insert_one(record)
        return Feedback(
            id=feedback_id,
            org_id=org_id,
            user_id=user_id,
            conversation_id=conversation_id,
            message_id=message_id,
            rating=rating,
            comment=comment,
            created_at=now,
        )
