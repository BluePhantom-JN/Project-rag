"""
Security API Endpoints: Threat Inspection and PII Redaction.
"""

from __future__ import annotations

from typing import Annotated
import structlog
from fastapi import APIRouter, Depends

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.schemas.common import ApiResponse
from app.api.v1.schemas.security import InspectPromptRequest, InspectPromptResponse
from app.modules.security.guard import PromptInjectionGuard
from app.modules.security.pii_redactor import PIIRedactor

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/security")


def get_guard() -> PromptInjectionGuard:
    return PromptInjectionGuard()


def get_redactor() -> PIIRedactor:
    return PIIRedactor()


@router.post(
    "/inspect",
    response_model=ApiResponse[InspectPromptResponse],
    summary="Inspect prompt for security threats, jailbreaks, and PII",
)
async def inspect_prompt(
    ctx: OrgContextHeader,
    request: InspectPromptRequest,
    guard: Annotated[PromptInjectionGuard, Depends(get_guard)],
    redactor: Annotated[PIIRedactor, Depends(get_redactor)],
) -> ApiResponse[InspectPromptResponse]:
    threat_res = guard.inspect(request.prompt)
    pii_res = redactor.redact(request.prompt)

    is_safe = not threat_res.is_threat and not pii_res.has_pii

    return ApiResponse(
        data=InspectPromptResponse(
            threat=threat_res,
            pii=pii_res,
            is_safe=is_safe
        )
    )
