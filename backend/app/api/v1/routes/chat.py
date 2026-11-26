"""
Chat & Conversation API Endpoints with Server-Sent Events (SSE) Streaming.
"""

from __future__ import annotations

import json
from typing import AsyncIterator
import structlog
from fastapi import APIRouter, Depends, Path, Query, status
from fastapi.responses import StreamingResponse

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.dependencies.chat import get_conversation_service, get_rag_orchestrator
from app.api.v1.schemas.chat import (
    CitationOut,
    ConversationDetailOut,
    ConversationOut,
    CreateConversationRequest,
    FeedbackOut,
    FeedbackRequest,
    MessageOut,
    SendMessageRequest,
)
from app.api.v1.schemas.common import ApiResponse
from app.core.constants import Permission
from app.modules.conversations.service import ConversationService
from app.modules.rag.orchestrator import RAGOrchestrator
from app.shared.models.chat import Conversation, Message

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/chat")


def _conv_to_out(c: Conversation) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        org_id=c.org_id,
        user_id=c.user_id,
        kb_id=c.kb_id,
        title=c.title,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _msg_to_out(m: Message) -> MessageOut:
    citations = [
        CitationOut(
            citation_index=c.citation_index,
            chunk_id=c.chunk_id,
            doc_id=c.doc_id,
            file_name=c.file_name,
            page_number=c.page_number,
            section_heading=c.section_heading,
            snippet=c.snippet,
            score=c.score,
        )
        for c in m.citations
    ]
    return MessageOut(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        citations=citations,
        retrieval_metadata=m.retrieval_metadata,
        created_at=m.created_at,
    )


@router.post(
    "/conversations",
    response_model=ApiResponse[ConversationOut],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation thread",
)
async def create_conversation(
    body: CreateConversationRequest,
    ctx: OrgContextHeader,
    conv_svc: ConversationService = Depends(get_conversation_service),
) -> ApiResponse[ConversationOut]:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)
    conv = await conv_svc.create_conversation(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        kb_id=body.kb_id,
        title=body.title or "New Conversation",
    )
    return ApiResponse(data=_conv_to_out(conv))


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationOut]],
    summary="List conversations for the authenticated user",
)
async def list_conversations(
    ctx: OrgContextHeader,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    conv_svc: ConversationService = Depends(get_conversation_service),
) -> ApiResponse[list[ConversationOut]]:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)
    conversations = await conv_svc.list_conversations(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        skip=skip,
        limit=limit,
    )
    return ApiResponse(data=[_conv_to_out(c) for c in conversations])


@router.get(
    "/conversations/{conv_id}",
    response_model=ApiResponse[ConversationDetailOut],
    summary="Get conversation detail with message history",
)
async def get_conversation_detail(
    ctx: OrgContextHeader,
    conv_id: str = Path(...),
    conv_svc: ConversationService = Depends(get_conversation_service),
) -> ApiResponse[ConversationDetailOut]:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)
    conv, messages = await conv_svc.get_conversation_with_messages(
        conv_id=conv_id,
        org_id=ctx.org_id,
    )
    return ApiResponse(
        data=ConversationDetailOut(
            conversation=_conv_to_out(conv),
            messages=[_msg_to_out(m) for m in messages],
        )
    )


@router.delete(
    "/conversations/{conv_id}",
    response_model=ApiResponse[dict[str, str]],
    summary="Delete conversation thread",
)
async def delete_conversation(
    ctx: OrgContextHeader,
    conv_id: str = Path(...),
    conv_svc: ConversationService = Depends(get_conversation_service),
) -> ApiResponse[dict[str, str]]:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)
    await conv_svc.delete_conversation(conv_id=conv_id, org_id=ctx.org_id)
    return ApiResponse(data={"message": f"Conversation '{conv_id}' deleted successfully"})


@router.post(
    "/conversations/{conv_id}/messages",
    summary="Post user message and receive streaming SSE RAG answer",
)
async def send_message_stream(
    body: SendMessageRequest,
    ctx: OrgContextHeader,
    conv_id: str = Path(...),
    conv_svc: ConversationService = Depends(get_conversation_service),
    orchestrator: RAGOrchestrator = Depends(get_rag_orchestrator),
) -> StreamingResponse:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)

    # Validate conversation exists and extract its kb_id
    conv, _ = await conv_svc.get_conversation_with_messages(conv_id, ctx.org_id)

    async def sse_event_stream() -> AsyncIterator[str]:
        generator = orchestrator.stream_rag_response(
            org_id=ctx.org_id,
            user_id=ctx.user_id,
            conversation_id=conv_id,
            kb_id=conv.kb_id,
            user_query=body.content,
            top_k=body.top_k,
            strategy=body.strategy,
            rerank=body.rerank,
        )

        async for event_item in generator:
            event_type = event_item.get("event", "message")
            event_data = event_item.get("data", {})
            yield f"event: {event_type}\ndata: {json.dumps(event_data)}\n\n"

    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/conversations/{conv_id}/messages/{msg_id}/feedback",
    response_model=ApiResponse[FeedbackOut],
    status_code=status.HTTP_201_CREATED,
    summary="Submit user feedback on assistant message",
)
async def submit_message_feedback(
    body: FeedbackRequest,
    ctx: OrgContextHeader,
    conv_id: str = Path(...),
    msg_id: str = Path(...),
    conv_svc: ConversationService = Depends(get_conversation_service),
) -> ApiResponse[FeedbackOut]:
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)
    feedback = await conv_svc.submit_feedback(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        conv_id=conv_id,
        message_id=msg_id,
        rating=body.rating,
        comment=body.comment,
    )
    return ApiResponse(
        data=FeedbackOut(
            id=feedback.id,
            message_id=feedback.message_id,
            rating=feedback.rating,
            comment=feedback.comment,
            created_at=feedback.created_at,
        )
    )
