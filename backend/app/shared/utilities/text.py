"""
Slug and text normalization utilities.

WHY slugify?
=============
An organization slug is the URL-safe, human-readable identifier for an org.
"Acme Corp Ltd." → "acme-corp-ltd"

Slugs serve two purposes:
  1. Cleaner URLs: /orgs/acme-corp vs /orgs/8f4a2c1d-...
  2. Readable audit logs and config references

We still use UUID as the primary key (_id) for stability — slugs can be
changed without breaking references, and UUIDs are collision-free.

The slugify algorithm:
  1. NFKD Unicode normalization — decomposes characters like ñ → n + combining tilde
  2. ASCII encoding with 'ignore' — drops non-ASCII combining marks
  3. Lowercase
  4. Remove non-word, non-space, non-hyphen characters
  5. Collapse whitespace and underscores to hyphens
  6. Strip leading/trailing hyphens
"""

from __future__ import annotations

import re
import unicodedata


def slugify(text: str, max_length: int = 60) -> str:
    """
    Convert *text* to a URL-safe, lowercase, hyphen-separated slug.

    Examples:
        slugify("Acme Corp Ltd.")   → "acme-corp-ltd"
        slugify("HR & Compliance")  → "hr-compliance"
        slugify("  spaces  ")       → "spaces"
    """
    # Unicode normalization — ñ → n + ̃ (combining tilde)
    text = unicodedata.normalize("NFKD", text)
    # Drop the combining marks, keep only ASCII
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    # Remove anything that is not a word character, whitespace, or hyphen
    text = re.sub(r"[^\w\s-]", "", text)
    # Collapse runs of whitespace and underscores to single hyphens
    text = re.sub(r"[\s_]+", "-", text)
    # Remove duplicate hyphens
    text = re.sub(r"-{2,}", "-", text)
    # Strip leading / trailing hyphens
    text = text.strip("-")
    # Truncate at a word boundary
    if len(text) > max_length:
        text = text[:max_length].rsplit("-", 1)[0]
    return text or "org"


def truncate(text: str, max_len: int, suffix: str = "...") -> str:
    """Truncate text to *max_len* characters with *suffix* if needed."""
    if len(text) <= max_len:
        return text
    return text[: max_len - len(suffix)] + suffix


def normalize_email(email: str) -> str:
    """Lowercase and strip whitespace from an email address."""
    return email.strip().lower()
