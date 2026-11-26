"""
Knowledge Base API Endpoints.
All routes resolve tenant context via the X-Organization-ID header.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Path, Query, Request, status

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.dependencies.ingestion import get_kb_service
from app.api.v1.dependencies.retrieval import get_retrieval_service
from app.api.v1.schemas.common import ApiResponse, PaginatedResponse, PaginationMeta
from app.api.v1.schemas.knowledge_bases import (
    ChunkingConfigSchema,
    KBCreateRequest,
    KBOut,
    KBUpdateRequest,
    RetrievalConfigSchema,
)
from app.api.v1.schemas.retrieval import (
    RetrievalQueryRequest,
    RetrievalQueryResponse,
    ScoredChunkResponse,
)
from app.core.constants import Permission
from app.modules.knowledge_bases.service import KBService
from app.modules.retrieval.service import RetrievalService
from app.shared.models.knowledge_base import ChunkingConfig, KnowledgeBase, RetrievalConfig

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/knowledge-bases")


def _kb_to_out(kb: KnowledgeBase) -> KBOut:
    return KBOut(
        id=kb.id,
        org_id=kb.org_id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        embedding_dimensions=kb.embedding_dimensions,
        chunking_config=ChunkingConfigSchema(**kb.chunking_config.model_dump()),
        retrieval_config=RetrievalConfigSchema(**kb.retrieval_config.model_dump()),
        document_count=kb.document_count,
        total_chunks=kb.total_chunks,
        is_active=kb.is_active,
        created_at=kb.created_at,
        updated_at=kb.updated_at,
    )


@router.post(
    "",
    response_model=ApiResponse[KBOut],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new knowledge base",
)
async def create_knowledge_base(
    body: KBCreateRequest,
    ctx: OrgContextHeader,
    request: Request,
    kb_svc: KBService = Depends(get_kb_service),
) -> ApiResponse[KBOut]:
    ctx.require_permission(Permission.CREATE_KNOWLEDGE_BASE)

    chunking = ChunkingConfig(**body.chunking_config.model_dump())
    retrieval = RetrievalConfig(**body.retrieval_config.model_dump())

    kb = await kb_svc.create_kb(
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        name=body.name,
        description=body.description,
        embedding_model=body.embedding_model,
        embedding_dimensions=body.embedding_dimensions,
        chunking_config=chunking,
        retrieval_config=retrieval,
        ip_address=request.client.host if request.client else None,
    )
    return ApiResponse(data=_kb_to_out(kb))


@router.get(
    "",
    response_model=PaginatedResponse[KBOut],
    summary="List knowledge bases in organization",
)
async def list_knowledge_bases(
    ctx: OrgContextHeader,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    kb_svc: KBService = Depends(get_kb_service),
) -> PaginatedResponse[KBOut]:
    ctx.require_permission(Permission.VIEW_KNOWLEDGE_BASE)
    skip = (page - 1) * page_size

    kbs, total = await kb_svc.list_kbs(ctx.org_id, skip=skip, limit=page_size)
    return PaginatedResponse(
        data=[_kb_to_out(kb) for kb in kbs],
        pagination=PaginationMeta.from_total(total=total, page=page, page_size=page_size),
    )


@router.get(
    "/{kb_id}",
    response_model=ApiResponse[KBOut],
    summary="Get knowledge base details",
)
async def get_knowledge_base(
    ctx: OrgContextHeader,
    kb_id: str = Path(...),
    kb_svc: KBService = Depends(get_kb_service),
) -> ApiResponse[KBOut]:
    ctx.require_permission(Permission.VIEW_KNOWLEDGE_BASE)
    kb = await kb_svc.get_kb(kb_id, ctx.org_id)
    return ApiResponse(data=_kb_to_out(kb))


@router.put(
    "/{kb_id}",
    response_model=ApiResponse[KBOut],
    summary="Update knowledge base settings",
)
async def update_knowledge_base(
    body: KBUpdateRequest,
    ctx: OrgContextHeader,
    request: Request,
    kb_id: str = Path(...),
    kb_svc: KBService = Depends(get_kb_service),
) -> ApiResponse[KBOut]:
    ctx.require_permission(Permission.UPDATE_KNOWLEDGE_BASE)

    chunking = (
        ChunkingConfig(**body.chunking_config.model_dump())
        if body.chunking_config
        else None
    )
    retrieval = (
        RetrievalConfig(**body.retrieval_config.model_dump())
        if body.retrieval_config
        else None
    )

    kb = await kb_svc.update_kb(
        kb_id=kb_id,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        name=body.name,
        description=body.description,
        chunking_config=chunking,
        retrieval_config=retrieval,
        ip_address=request.client.host if request.client else None,
    )
    return ApiResponse(data=_kb_to_out(kb))


@router.delete(
    "/{kb_id}",
    response_model=ApiResponse[dict[str, str]],
    summary="Delete knowledge base",
)
async def delete_knowledge_base(
    ctx: OrgContextHeader,
    request: Request,
    kb_id: str = Path(...),
    kb_svc: KBService = Depends(get_kb_service),
) -> ApiResponse[dict[str, str]]:
    ctx.require_permission(Permission.DELETE_KNOWLEDGE_BASE)
    await kb_svc.delete_kb(
        kb_id=kb_id,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        ip_address=request.client.host if request.client else None,
    )
    return ApiResponse(data={"message": f"Knowledge base '{kb_id}' deleted successfully"})


@router.post(
    "/{kb_id}/retrieve",
    response_model=ApiResponse[RetrievalQueryResponse],
    summary="Retrieve relevant chunks from knowledge base",
)
async def retrieve_kb_chunks(
    body: RetrievalQueryRequest,
    ctx: OrgContextHeader,
    kb_id: str = Path(...),
    retrieval_svc: RetrievalService = Depends(get_retrieval_service),
) -> ApiResponse[RetrievalQueryResponse]:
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
    return ApiResponse(
        data=RetrievalQueryResponse(
            query=body.query,
            kb_id=kb_id,
            strategy=body.strategy or "hybrid",
            reranked=bool(body.rerank),
            total_results=len(results),
            results=results,
        )
    )

