"""
Shared utilities — file hashing and content integrity checks.

WHY content checksums for documents?
======================================
1. DEDUPLICATION: If the same file is uploaded twice to the same KB, we can
   detect it via SHA-256 checksum and skip re-processing.  This saves API
   costs and processing time.

2. INTEGRITY: We store the checksum at upload time and verify it before
   parsing.  If the stored file is corrupt or tampered with, the checksum
   mismatch is detected before we waste embedding API quota on bad data.

3. CHANGE DETECTION: When re-embedding chunks, comparing checksums tells us
   whether a chunk's content actually changed.  Unchanged chunks don't need
   re-embedding (saves Gemini API calls).

WHY SHA-256 and not MD5?
========================
MD5 has known collision vulnerabilities — two different files can produce the
same hash.  For a file integrity system, collisions are a security risk.
SHA-256 has no known practical collisions and is fast enough for files up to
hundreds of MB.
"""

from __future__ import annotations

import hashlib


def compute_sha256(data: bytes) -> str:
    """Return the hex-encoded SHA-256 hash of *data*."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_streaming(file_obj) -> str:
    """
    Compute SHA-256 of a file-like object without loading it entirely into RAM.

    Reads in 64 KB chunks — suitable for files larger than available RAM.
    After this call, file_obj.tell() is at the end; call file_obj.seek(0)
    to reset before uploading.
    """
    hasher = hashlib.sha256()
    chunk_size = 65_536  # 64 KB
    while True:
        chunk = file_obj.read(chunk_size)
        if not chunk:
            break
        hasher.update(chunk)
    return hasher.hexdigest()
