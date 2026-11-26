"""
Unit tests for Sensitive Data & PII Redactor.
"""

from __future__ import annotations

import pytest

from app.modules.security.pii_redactor import PIIRedactor, luhn_checksum_valid
from app.modules.security.schemas import PIIType


@pytest.fixture
def redactor():
    return PIIRedactor()


def test_luhn_algorithm():
    # Valid Visa card sample
    assert luhn_checksum_valid("4532015112830366")
    # Invalid card number
    assert not luhn_checksum_valid("4532015112830367")
    # Too short or long
    assert not luhn_checksum_valid("12345")


def test_redact_ssn(redactor: PIIRedactor):
    text = "The employee's SSN is 123-45-6789 for tax filing."
    res = redactor.redact(text)
    assert res.has_pii
    assert len(res.matches) == 1
    assert res.matches[0].pii_type == PIIType.SSN
    assert "[REDACTED_SSN]" in res.redacted_text
    assert "123-45-6789" not in res.redacted_text


def test_redact_email(redactor: PIIRedactor):
    text = "Contact support at admin.ops@enterprise-corp.com or john.doe@example.org."
    res = redactor.redact(text)
    assert res.has_pii
    assert len(res.matches) == 2
    assert all(m.pii_type == PIIType.EMAIL for m in res.matches)
    assert "[REDACTED_EMAIL]" in res.redacted_text
    assert "admin.ops@enterprise-corp.com" not in res.redacted_text


def test_redact_credit_card(redactor: PIIRedactor):
    # Valid Luhn card
    text = "Payment billed to card 4532015112830366 on invoice."
    res = redactor.redact(text)
    assert res.has_pii
    assert any(m.pii_type == PIIType.CREDIT_CARD for m in res.matches)
    assert "[REDACTED_CARD]" in res.redacted_text
    assert "4532015112830366" not in res.redacted_text


def test_redact_api_key(redactor: PIIRedactor):
    text = "Secret key sk-1234567890abcdef1234567890abcdef and AWS AKIAIOSFODNN7EXAMPLE."
    res = redactor.redact(text)
    assert res.has_pii
    assert len(res.matches) == 2
    assert all(m.pii_type == PIIType.API_KEY for m in res.matches)
    assert "[REDACTED_API_KEY]" in res.redacted_text


def test_redact_ipv4(redactor: PIIRedactor):
    text = "Host server located at 192.168.1.100 internally."
    res = redactor.redact(text)
    assert res.has_pii
    assert any(m.pii_type == PIIType.IP_ADDRESS for m in res.matches)
    assert "[REDACTED_IP]" in res.redacted_text


def test_compound_pii_redaction(redactor: PIIRedactor):
    text = (
        "User Alice (alice@test.com, SSN: 987-65-4321, phone: 555-123-4567) "
        "deployed API key sk-99999999999999999999999999999999 to server 10.0.0.1."
    )
    res = redactor.redact(text)
    assert res.has_pii
    assert len(res.matches) >= 4
    assert "alice@test.com" not in res.redacted_text
    assert "987-65-4321" not in res.redacted_text
    assert "sk-99999999999999999999999999999999" not in res.redacted_text
