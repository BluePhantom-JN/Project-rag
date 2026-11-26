"""
Sensitive Data & Personally Identifiable Information (PII) Redactor.

Redacts:
1. Social Security Numbers (SSN)
2. Credit Card Numbers (with Luhn algorithm validation)
3. Email Addresses
4. Phone Numbers (Domestic and International)
5. Cloud API Keys & Secrets (OpenAI, AWS, GitHub)
6. IPv4 Addresses
"""

from __future__ import annotations

import re
from typing import List
import structlog

from app.modules.security.schemas import PIIMatch, PIIType, RedactionResult

logger = structlog.get_logger(__name__)


def luhn_checksum_valid(card_number_str: str) -> bool:
    """Validate credit card number using standard Luhn algorithm (Mod 10)."""
    digits = [int(c) for c in card_number_str if c.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False

    checksum = 0
    reverse_digits = digits[::-1]
    for i, digit in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = digit * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += digit
    return checksum % 10 == 0


class PIIRedactor:
    """Detects and masks sensitive personal information and credentials."""

    # Regex patterns
    SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
    EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    PHONE_PATTERN = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
    API_KEY_PATTERN = re.compile(r"\b(?:sk-[a-zA-Z0-9]{32,}|AKIA[0-9A-Z]{16}|ghp_[a-zA-Z0-9]{36})\b")
    IPV4_PATTERN = re.compile(r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b")
    CREDIT_CARD_CANDIDATE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b|\b\d{13,19}\b")

    def redact(self, text: str) -> RedactionResult:
        """
        Scan text, identify PII, and generate redacted output.
        """
        if not text:
            return RedactionResult(original_text="", redacted_text="", matches=[], has_pii=False)

        matches: List[PIIMatch] = []

        # 1. SSN Check
        for m in self.SSN_PATTERN.finditer(text):
            matches.append(PIIMatch(
                pii_type=PIIType.SSN,
                start=m.start(),
                end=m.end(),
                text=m.group(),
                masked="[REDACTED_SSN]"
            ))

        # 2. API Keys
        for m in self.API_KEY_PATTERN.finditer(text):
            matches.append(PIIMatch(
                pii_type=PIIType.API_KEY,
                start=m.start(),
                end=m.end(),
                text=m.group(),
                masked="[REDACTED_API_KEY]"
            ))

        # 3. Credit Cards (with Luhn validation)
        for m in self.CREDIT_CARD_CANDIDATE.finditer(text):
            raw = m.group()
            clean_digits = re.sub(r"\D", "", raw)
            if luhn_checksum_valid(clean_digits):
                matches.append(PIIMatch(
                    pii_type=PIIType.CREDIT_CARD,
                    start=m.start(),
                    end=m.end(),
                    text=raw,
                    masked="[REDACTED_CARD]"
                ))

        # 4. Emails
        for m in self.EMAIL_PATTERN.finditer(text):
            matches.append(PIIMatch(
                pii_type=PIIType.EMAIL,
                start=m.start(),
                end=m.end(),
                text=m.group(),
                masked="[REDACTED_EMAIL]"
            ))

        # 5. Phones (avoid overlap with SSN or Credit Card)
        existing_spans = {(m.start, m.end) for m in matches}
        for m in self.PHONE_PATTERN.finditer(text):
            start, end = m.start(), m.end()
            # Verify no span intersection
            if not any(max(start, s) < min(end, e) for s, e in existing_spans):
                matches.append(PIIMatch(
                    pii_type=PIIType.PHONE_NUMBER,
                    start=start,
                    end=end,
                    text=m.group(),
                    masked="[REDACTED_PHONE]"
                ))

        # 6. IPv4 Addresses (avoid overlap)
        existing_spans = {(m.start, m.end) for m in matches}
        for m in self.IPV4_PATTERN.finditer(text):
            start, end = m.start(), m.end()
            if not any(max(start, s) < min(end, e) for s, e in existing_spans):
                matches.append(PIIMatch(
                    pii_type=PIIType.IP_ADDRESS,
                    start=start,
                    end=end,
                    text=m.group(),
                    masked="[REDACTED_IP]"
                ))

        if not matches:
            return RedactionResult(
                original_text=text,
                redacted_text=text,
                matches=[],
                has_pii=False
            )

        # Sort matches in reverse order of start index to safely replace without offsets drifting
        sorted_matches = sorted(matches, key=lambda x: x.start, reverse=True)
        redacted = text
        for item in sorted_matches:
            redacted = redacted[:item.start] + item.masked + redacted[item.end:]

        return RedactionResult(
            original_text=text,
            redacted_text=redacted,
            matches=sorted(matches, key=lambda x: x.start),
            has_pii=True
        )
