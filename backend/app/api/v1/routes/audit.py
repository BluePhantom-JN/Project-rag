"""
Audit API Endpoints: Query compliance and security audit logs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Optional
import structlog
from fastapi import APIRouter, Depends, Query

from app.api.v1.dependencies.auth import TenantContext, require_permission
from app.api.v1.schemas.audit import AuditLogListResponse, AuditLogOut
from app.api.v1.schemas.common import ApiResponse
from app.core.constants import Permission
from app.modules.audit.service import AuditService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/audit")


def get_audit_service() -> AuditService:
    return AuditService()


@router.get(
    "/logs",
    response_model=ApiResponse[AuditLogListResponse],
    summary="Query tenant audit trail records",
)
async def get_audit_logs(
    ctx: Annotated[TenantContext, Depends(require_permission(Permission.VIEW_AUDIT_LOGS))],
    audit_service: Annotated[AuditService, Depends(get_audit_service)],
    user_id: Optional[str] = Query(None, description="Filter by initiating user ID"),
    action: Optional[str] = Query(None, description="Filter by audit action (e.g. 'auth.login')"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    from_date: Optional[datetime] = Query(None, description="Start date (ISO8601)"),
    to_date: Optional[datetime] = Query(None, description="End date (ISO8601)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> ApiResponse[AuditLogListResponse]:
    logs, total = await audit_service.query_audit_logs(
        org_id=ctx.org_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )

    items = [
        AuditLogOut(
            id=log.id,
            org_id=log.org_id,
            user_id=log.user_id,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            status=log.status,
            ip_address=log.ip_address,
            user_agent=log.user_agent,
            details=log.details,
            timestamp=log.timestamp,
        )
        for log in logs
    ]

    return ApiResponse(
        data=AuditLogListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
    )
