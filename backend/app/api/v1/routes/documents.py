"""
Document Management and Ingestion API Endpoints.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, File, Path, Query, Request, UploadFile, status

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.dependencies.ingestion import get_document_service, get_ingestion_service
from app.api.v1.schemas.common import ApiResponse, PaginatedResponse, PaginationMeta
from app.api.v1.schemas.documents import DocumentOut, DocumentUploadResponse, IngestionJobOut
from app.core.constants import Permission
from app.modules.documents.service import DocumentService
from app.modules.ingestion.service import IngestionService
from app.shared.models.document import Document, IngestionJob

logger = structlog.get_logger(__name__)
router = APIRouter()


def _doc_to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        org_id=doc.org_id,
        kb_id=doc.kb_id,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        content_checksum=doc.content_checksum,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        processing_status=doc.processing_status,
        processing_version=doc.processing_version,
        total_pages=doc.total_pages,
        total_chunks=doc.total_chunks,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _job_to_out(job: IngestionJob) -> IngestionJobOut:
    return IngestionJobOut(
        id=job.id,
        org_id=job.org_id,
        kb_id=job.kb_id,
        doc_id=job.doc_id,
        correlation_id=job.correlation_id,
        stage=job.stage,
        status=job.status,
        retry_count=job.retry_count,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


# =============================================================================
# Document Upload & KB Document Listing
# =============================================================================

@router.post(
    "/knowledge-bases/{kb_id}/documents",
    response_model=ApiResponse[DocumentUploadResponse],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a document to a knowledge base",
)
async def upload_document(
    ctx: OrgContextHeader,
    request: Request,
    kb_id: str = Path(...),
    file: UploadFile = File(...),
    ingest_svc: IngestionService = Depends(get_ingestion_service),
) -> ApiResponse[DocumentUploadResponse]:
    """Upload a document. Triggers asynchronous parsing, chunking, and indexing pipeline."""
    ctx.require_permission(Permission.UPLOAD_DOCUMENT)

    content = await file.read()
    filename = file.filename or "uploaded_file"

    correlation_id = request.headers.get("X-Correlation-ID")
    client_ip = request.client.host if request.client else None

    doc, job = await ingest_svc.ingest_document(
        org_id=ctx.org_id,
        kb_id=kb_id,
        user_id=ctx.user_id,
        filename=filename,
        content=content,
        ip_address=client_ip,
        correlation_id=correlation_id,
    )

    return ApiResponse(
        data=DocumentUploadResponse(
            document=_doc_to_out(doc),
            job=_job_to_out(job),
        )
    )


@router.get(
    "/knowledge-bases/{kb_id}/documents",
    response_model=PaginatedResponse[DocumentOut],
    summary="List documents in a knowledge base",
)
async def list_kb_documents(
    ctx: OrgContextHeader,
    kb_id: str = Path(...),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    doc_svc: DocumentService = Depends(get_document_service),
) -> PaginatedResponse[DocumentOut]:
    ctx.require_permission(Permission.VIEW_DOCUMENT)
    skip = (page - 1) * page_size

    docs, total = await doc_svc.list_documents(kb_id=kb_id, org_id=ctx.org_id, skip=skip, limit=page_size)
    return PaginatedResponse(
        data=[_doc_to_out(d) for d in docs],
        pagination=PaginationMeta.from_total(total=total, page=page, page_size=page_size),
    )


@router.get(
    "/documents",
    response_model=PaginatedResponse[DocumentOut],
    summary="List documents in the organization, optionally filtered by knowledge base",
)
async def list_org_documents(
    ctx: OrgContextHeader,
    kb_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=100),
    doc_svc: DocumentService = Depends(get_document_service),
) -> PaginatedResponse[DocumentOut]:
    ctx.require_permission(Permission.VIEW_DOCUMENT)
    skip = (page - 1) * page_size
    docs, total = await doc_svc.list_documents(kb_id=kb_id, org_id=ctx.org_id, skip=skip, limit=page_size)
    return PaginatedResponse(
        data=[_doc_to_out(d) for d in docs],
        pagination=PaginationMeta.from_total(total=total, page=page, page_size=page_size),
    )


# =============================================================================
# Document Details & Deletion
# =============================================================================

@router.get(
    "/documents/{doc_id}",
    response_model=ApiResponse[DocumentOut],
    summary="Get document details and processing status",
)
async def get_document(
    ctx: OrgContextHeader,
    doc_id: str = Path(...),
    doc_svc: DocumentService = Depends(get_document_service),
) -> ApiResponse[DocumentOut]:
    ctx.require_permission(Permission.VIEW_DOCUMENT)
    doc = await doc_svc.get_document(doc_id=doc_id, org_id=ctx.org_id)
    return ApiResponse(data=_doc_to_out(doc))


@router.delete(
    "/documents/{doc_id}",
    response_model=ApiResponse[dict[str, str]],
    summary="Delete a document and its chunks",
)
async def delete_document(
    ctx: OrgContextHeader,
    request: Request,
    doc_id: str = Path(...),
    doc_svc: DocumentService = Depends(get_document_service),
) -> ApiResponse[dict[str, str]]:
    ctx.require_permission(Permission.DELETE_DOCUMENT)
    client_ip = request.client.host if request.client else None

    await doc_svc.delete_document(
        doc_id=doc_id,
        org_id=ctx.org_id,
        user_id=ctx.user_id,
        ip_address=client_ip,
    )
    return ApiResponse(data={"message": f"Document '{doc_id}' deleted successfully"})
