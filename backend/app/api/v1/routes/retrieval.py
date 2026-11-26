"""
Retrieval API Endpoints — dense, sparse, and hybrid search with reranking.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Path, Request, status

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.dependencies.retrieval import get_retrieval_service
from app.api.v1.schemas.common import ApiResponse
from app.api.v1.schemas.retrieval import (
    RetrievalQueryRequest,
    RetrievalQueryResponse,
    ScoredChunkResponse,
)
from app.core.constants import Permission
from app.modules.retrieval.service import RetrievalService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/retrieval")


def _to_query_response(
    query: str,
    kb_id: str,
    strategy: str,
    reranked: bool,
    chunks: list,
) -> RetrievalQueryResponse:
    results = [
        ScoredChunkResponse(
            chunk_id=c.chunk_id,
            doc_id=c.doc_id,
            kb_id=c.kb_id,
            content=c.content,
            score=c.score,
            dense_score=c.dense_score,
            sparse_score=c.sparse_score,
            rerank_score=c.rerank_score,
            chunk_index=c.chunk_index,
            page_number=c.page_number,
            section_heading=c.section_heading,
            token_count=c.token_count,
            metadata=c.metadata,
        )
        for c in chunks
    ]
    return RetrievalQueryResponse(
        query=query,
        kb_id=kb_id,
        strategy=strategy,
        reranked=reranked,
        total_results=len(results),
        results=results,
    )


@router.post(
    "/kb/{kb_id}",
    response_model=ApiResponse[RetrievalQueryResponse],
    status_code=status.HTTP_200_OK,
    summary="Query a knowledge base with hybrid retrieval and reranking",
)
async def retrieve_from_kb(
    kb_id: str,
    body: RetrievalQueryRequest,
    ctx: OrgContextHeader,
    retrieval_svc: RetrievalService = Depends(get_retrieval_service),
) -> ApiResponse[RetrievalQueryResponse]:
    """Retrieve ranked passages from a Knowledge Base using configured or overridden strategies."""
    ctx.require_permission(Permission.QUERY_KNOWLEDGE_BASE)

    chunks = await retrieval_svc.retrieve(
        org_id=ctx.org_id,
        kb_id=kb_id,
        query=body.query,
        top_k=body.top_k,
        similarity_threshold=body.similarity_threshold,
        strategy=body.strategy,
        doc_ids=body.doc_ids,
        rerank=body.rerank,
    )

    strategy_used = body.strategy or "hybrid"
    rerank_used = body.rerank is True

    return ApiResponse(
        data=_to_query_response(
            query=body.query,
            kb_id=kb_id,
            strategy=strategy_used,
            reranked=rerank_used,
            chunks=chunks,
        )
    )


@router.post(
    "/search",
    response_model=ApiResponse[RetrievalQueryResponse],
    status_code=status.HTTP_200_OK,
    summary="Dense semantic retrieval playground",
)
async def dense_search_playground(
    kb_id: str,
    body: RetrievalQueryRequest,
    ctx: OrgContextHeader,
    retrieval_svc: RetrievalService = Depends(get_retrieval_service),
) -> ApiResponse[RetrievalQueryResponse]:
    """Execute dense semantic search directly."""
    ctx.require_permission(Permission.USE_RETRIEVAL_PLAYGROUND)

    chunks = await retrieval_svc.retrieve(
        org_id=ctx.org_id,
        kb_id=kb_id,
        query=body.query,
        top_k=body.top_k,
        similarity_threshold=body.similarity_threshold,
        strategy="dense",
        doc_ids=body.doc_ids,
        rerank=False,
    )

    return ApiResponse(
        data=_to_query_response(
            query=body.query,
            kb_id=kb_id,
            strategy="dense",
            reranked=False,
            chunks=chunks,
        )
    )


@router.post(
    "/hybrid-search",
    response_model=ApiResponse[RetrievalQueryResponse],
    status_code=status.HTTP_200_OK,
    summary="Hybrid retrieval playground",
)
async def hybrid_search_playground(
    kb_id: str,
    body: RetrievalQueryRequest,
    ctx: OrgContextHeader,
    retrieval_svc: RetrievalService = Depends(get_retrieval_service),
) -> ApiResponse[RetrievalQueryResponse]:
    """Execute hybrid search (Dense + BM25 with RRF) directly."""
    ctx.require_permission(Permission.USE_RETRIEVAL_PLAYGROUND)

    chunks = await retrieval_svc.retrieve(
        org_id=ctx.org_id,
        kb_id=kb_id,
        query=body.query,
        top_k=body.top_k,
        similarity_threshold=body.similarity_threshold,
        strategy="hybrid",
        doc_ids=body.doc_ids,
        rerank=body.rerank or False,
    )

    return ApiResponse(
        data=_to_query_response(
            query=body.query,
            kb_id=kb_id,
            strategy="hybrid",
            reranked=bool(body.rerank),
            chunks=chunks,
        )
    )
