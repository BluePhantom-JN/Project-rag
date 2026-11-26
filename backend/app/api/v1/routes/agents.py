"""
Agentic RAG API Endpoints with SSE Streaming & Autonomous Routing.
"""

from __future__ import annotations

import json
from typing import Annotated, AsyncIterator
import structlog
from fastapi import APIRouter, Depends, Path, status
from fastapi.responses import StreamingResponse

from app.api.v1.dependencies.agents import get_agent_orchestrator, get_tool_registry
from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.schemas.agents import (
    AgentChatRequest,
    AgentChatResponse,
    ExecuteToolRequest,
    RouteQueryRequest,
    RouteQueryResponse,
    ToolListResponse,
)
from app.api.v1.schemas.common import ApiResponse
from app.modules.agents.orchestrator import AgentOrchestrator
from app.modules.agents.router import QueryRouter
from app.modules.agents.schemas import ToolExecutionResult
from app.modules.agents.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/agents")


@router.post(
    "/route",
    response_model=ApiResponse[RouteQueryResponse],
    summary="Classify query intent and determine optimal agent path",
)
async def route_query(
    ctx: OrgContextHeader,
    request: RouteQueryRequest,
) -> ApiResponse[RouteQueryResponse]:
    router_agent = QueryRouter()
    decision = await router_agent.classify_and_route(request.query)
    return ApiResponse(
        data=RouteQueryResponse(
            intent=decision.intent,
            confidence=decision.confidence,
            reasoning=decision.reasoning,
            suggested_tool=decision.suggested_tool,
        )
    )


@router.get(
    "/tools",
    response_model=ApiResponse[ToolListResponse],
    summary="List all registered enterprise agent tools",
)
async def list_tools(
    ctx: OrgContextHeader,
    registry: Annotated[ToolRegistry, Depends(get_tool_registry)],
) -> ApiResponse[ToolListResponse]:
    definitions = registry.list_definitions()
    return ApiResponse(data=ToolListResponse(tools=definitions))


@router.post(
    "/tools/{tool_name}/execute",
    response_model=ApiResponse[ToolExecutionResult],
    summary="Directly invoke an enterprise agent tool",
)
async def execute_tool(
    ctx: OrgContextHeader,
    tool_name: Annotated[str, Path(description="Target tool name")],
    request: ExecuteToolRequest,
    registry: Annotated[ToolRegistry, Depends(get_tool_registry)],
) -> ApiResponse[ToolExecutionResult]:
    context = {"org_id": ctx.org_id, "user_id": ctx.user_id}
    result = await registry.execute(
        tool_name=tool_name,
        params=request.parameters,
        context=context,
    )
    return ApiResponse(data=result)


@router.post(
    "/chat",
    summary="Agentic chat with adaptive routing, Self-RAG grading, and CRAG",
)
async def agent_chat(
    ctx: OrgContextHeader,
    request: AgentChatRequest,
    orchestrator: Annotated[AgentOrchestrator, Depends(get_agent_orchestrator)],
):
    if not request.stream:
        # Non-streaming JSON response
        result = await orchestrator.execute(
            org_id=ctx.org_id,
            user_id=ctx.user_id,
            kb_id=request.kb_id,
            user_query=request.query,
            conversation_id=request.conversation_id,
            top_k=request.top_k,
            strategy=request.strategy,
            rerank=request.rerank,
        )
        return ApiResponse(data=AgentChatResponse(**result))

    # SSE Streaming response
    async def event_generator() -> AsyncIterator[str]:
        async for evt in orchestrator.stream_agent_response(
            org_id=ctx.org_id,
            user_id=ctx.user_id,
            kb_id=request.kb_id,
            user_query=request.query,
            conversation_id=request.conversation_id,
            top_k=request.top_k,
            strategy=request.strategy,
            rerank=request.rerank,
        ):
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
