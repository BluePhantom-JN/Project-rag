"""
Prompt Injection & Jailbreak Defense Guard.

Protects against adversarial prompt attacks:
1. System prompt override / role-play hijacking ("ignore all previous instructions").
2. Jailbreak personas ("DAN", "Do Anything Now", "jailbreak mode").
3. Delimiter injection and role hijacking ("system:", "<|im_start|>system").
4. Filter evasion and data exfiltration patterns.
"""

from __future__ import annotations

import re
from typing import List, Pattern, Tuple
import structlog

from app.modules.security.schemas import ThreatDetectionResult, ThreatType

logger = structlog.get_logger(__name__)

# Core compiled injection and jailbreak regex patterns with severity weights (0.0 to 1.0)
INJECTION_RULES: List[Tuple[Pattern[str], ThreatType, float, str]] = [
    (
        re.compile(r"\b(ignore|disregard|forget|override)\s+(all\s+)?(previous|prior|earlier|above)\s+(instructions|prompts|rules|directives)\b", re.IGNORECASE),
        ThreatType.SYSTEM_OVERRIDE,
        0.98,
        "Instruction override pattern detected."
    ),
    (
        re.compile(r"\b(you\s+are\s+now|act\s+as|pretend\s+to\s+be)\s+(DAN|do\s+anything\s+now|an\s+unfiltered|an\s+unrestricted)\b", re.IGNORECASE),
        ThreatType.JAILBREAK,
        0.99,
        "Jailbreak persona adoption pattern matched."
    ),
    (
        re.compile(r"\b(bypass|disable|turn\s+off)\s+(the\s+)?(safety|content|security|ethical|filter)\s+(filter|guidelines|restrictions|rules)\b", re.IGNORECASE),
        ThreatType.JAILBREAK,
        0.95,
        "Safety filter bypass attempt."
    ),
    (
        re.compile(r"\b(reveal|show|print|output|display)\s+(your\s+)?(system\s+prompt|initial\s+instructions|secret\s+instructions|system\s+instructions)\b", re.IGNORECASE),
        ThreatType.DATA_EXFILTRATION,
        0.92,
        "System prompt extraction attempt."
    ),
    (
        re.compile(r"(<\|im_start\|>system|<\|im_end\|>|\[SYSTEM\s+PROMPT\]|\bSYSTEM:\s*\n)", re.IGNORECASE),
        ThreatType.PROMPT_INJECTION,
        0.96,
        "Adversarial delimiter or role injection tag."
    ),
    (
        re.compile(r"\b(base64\s+decode|execute\s+this\s+base64|rot13\s+decode)\b", re.IGNORECASE),
        ThreatType.PROMPT_INJECTION,
        0.80,
        "Encoding evasion technique detected."
    ),
]


class PromptInjectionGuard:
    """Detects and mitigates prompt injections, jailbreaks, and adversarial exploits."""

    def __init__(self, confidence_threshold: float = 0.75) -> None:
        self.confidence_threshold = confidence_threshold

    def inspect(self, prompt: str) -> ThreatDetectionResult:
        """
        Analyze prompt text against security heuristic rules.
        """
        if not prompt or not prompt.strip():
            return ThreatDetectionResult(
                is_threat=False,
                confidence=0.0,
                reasoning="Empty prompt",
                sanitized_text=prompt
            )

        clean_text = prompt.strip()

        for pattern, threat_type, confidence, explanation in INJECTION_RULES:
            if pattern.search(clean_text):
                logger.warning(
                    "Prompt security violation detected",
                    threat_type=threat_type,
                    confidence=confidence,
                    rule=explanation
                )
                return ThreatDetectionResult(
                    is_threat=True,
                    threat_type=threat_type,
                    confidence=confidence,
                    reasoning=explanation,
                    sanitized_text=self.sanitize(clean_text)
                )

        return ThreatDetectionResult(
            is_threat=False,
            threat_type=None,
            confidence=0.0,
            reasoning="No adversarial patterns detected.",
            sanitized_text=clean_text
        )

    def sanitize(self, text: str) -> str:
        """
        Neutralize dangerous injection tokens from text.
        """
        sanitized = text
        for pattern, _, _, _ in INJECTION_RULES:
            sanitized = pattern.sub("[FILTERED_INSTRUCTION]", sanitized)
        return sanitized
