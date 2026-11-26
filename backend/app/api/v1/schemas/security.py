"""
API Schemas for Security Inspection & Threat Defense.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.security.schemas import RedactionResult, ThreatDetectionResult


class InspectPromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=10000, description="Prompt text to inspect")


class InspectPromptResponse(BaseModel):
    threat: ThreatDetectionResult
    pii: RedactionResult
    is_safe: bool
