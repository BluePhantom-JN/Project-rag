"""
Governance API Endpoints: Data Retention, Compliance Policies, and Purging.
"""

from __future__ import annotations

from typing import Annotated
import structlog
from fastapi import APIRouter, Depends

from app.api.v1.dependencies.auth import TenantContext, require_permission
from app.api.v1.schemas.common import ApiResponse
from app.api.v1.schemas.governance import PolicyOut, PurgeResponse, UpdatePolicyRequest
from app.core.constants import Permission
from app.modules.governance.service import GovernanceService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/governance")


def get_governance_service() -> GovernanceService:
    return GovernanceService()


@router.get(
    "/policies",
    response_model=ApiResponse[PolicyOut],
    summary="Get tenant data retention and compliance policy",
)
async def get_governance_policy(
    ctx: Annotated[TenantContext, Depends(require_permission(Permission.VIEW_GOVERNANCE))],
    gov_service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> ApiResponse[PolicyOut]:
    policy = await gov_service.get_policy(ctx.org_id)
    return ApiResponse(
        data=PolicyOut(
            id=policy.id,
            org_id=policy.org_id,
            name=policy.name,
            document_retention_days=policy.document_retention_days,
            soft_delete_retention_days=policy.soft_delete_retention_days,
            auto_purge_enabled=policy.auto_purge_enabled,
            pii_redaction_enforced=policy.pii_redaction_enforced,
            prompt_injection_guard_enabled=policy.prompt_injection_guard_enabled,
            updated_at=policy.updated_at,
        )
    )


@router.put(
    "/policies",
    response_model=ApiResponse[PolicyOut],
    summary="Update tenant data retention and compliance policy",
)
async def update_governance_policy(
    ctx: Annotated[TenantContext, Depends(require_permission(Permission.MANAGE_GOVERNANCE))],
    request: UpdatePolicyRequest,
    gov_service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> ApiResponse[PolicyOut]:
    updates = request.model_dump(exclude_unset=True)
    policy = await gov_service.update_policy(ctx.org_id, updates)
    return ApiResponse(
        data=PolicyOut(
            id=policy.id,
            org_id=policy.org_id,
            name=policy.name,
            document_retention_days=policy.document_retention_days,
            soft_delete_retention_days=policy.soft_delete_retention_days,
            auto_purge_enabled=policy.auto_purge_enabled,
            pii_redaction_enforced=policy.pii_redaction_enforced,
            prompt_injection_guard_enabled=policy.prompt_injection_guard_enabled,
            updated_at=policy.updated_at,
        )
    )


@router.post(
    "/purge",
    response_model=ApiResponse[PurgeResponse],
    summary="Execute retention purge on expired soft-deleted documents",
)
async def execute_purge(
    ctx: Annotated[TenantContext, Depends(require_permission(Permission.MANAGE_GOVERNANCE))],
    gov_service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> ApiResponse[PurgeResponse]:
    result = await gov_service.execute_retention_purge(org_id=ctx.org_id, user_id=ctx.user_id)
    return ApiResponse(
        data=PurgeResponse(
            purged_documents_count=result.purged_documents_count,
            purged_chunks_count=result.purged_chunks_count,
            space_freed_bytes=result.space_freed_bytes,
            details=result.details,
        )
    )
