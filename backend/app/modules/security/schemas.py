"""
Security schemas for Threat Detection, Prompt Injection Guards, and PII Redaction.
"""

from __future__ import annotations

from enum import StrEnum
from typing import List, Optional
from pydantic import BaseModel, Field


class ThreatType(StrEnum):
    """Categorization of detected security threats."""
    PROMPT_INJECTION = "prompt_injection"
    JAILBREAK = "jailbreak"
    SYSTEM_OVERRIDE = "system_override"
    DATA_EXFILTRATION = "data_exfiltration"


class ThreatDetectionResult(BaseModel):
    """Result of prompt security analysis."""
    is_threat: bool
    threat_type: Optional[ThreatType] = None
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    reasoning: str = ""
    sanitized_text: str


class PIIType(StrEnum):
    """Types of Personally Identifiable Information and sensitive tokens."""
    EMAIL = "email"
    PHONE_NUMBER = "phone_number"
    SSN = "ssn"
    CREDIT_CARD = "credit_card"
    API_KEY = "api_key"
    IP_ADDRESS = "ip_address"


class PIIMatch(BaseModel):
    """A detected sensitive data instance."""
    pii_type: PIIType
    start: int
    end: int
    text: str
    masked: str


class RedactionResult(BaseModel):
    """Result of sensitive data detection and redaction."""
    original_text: str
    redacted_text: str
    matches: List[PIIMatch] = Field(default_factory=list)
    has_pii: bool = False


class RateLimitStatus(BaseModel):
    """Current rate limit allocation and consumption."""
    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
