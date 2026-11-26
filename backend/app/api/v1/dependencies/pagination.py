"""
Pagination query-parameter dependency.

USAGE in a route:
    @router.get("/documents")
    async def list_documents(
        pagination: PaginationParams = Depends(),
        ...
    ):
        skip = pagination.skip
        limit = pagination.page_size

FastAPI extracts page and page_size from the query string automatically.
"""

from __future__ import annotations

from fastapi import Query
from pydantic import BaseModel, Field, model_validator


class PaginationParams(BaseModel):
    """
    Validated pagination parameters extracted from query string.

    Prevents:
      - Negative page numbers
      - page_size=0 (would cause division by zero in PaginationMeta)
      - Excessively large page sizes (would cause high DB load)
    """

    page: int = Field(Query(default=1, ge=1, description="Page number (1-based)"))
    page_size: int = Field(
        Query(default=20, ge=1, le=100, description="Items per page (max 100)")
    )

    @property
    def skip(self) -> int:
        """MongoDB/SQL offset — number of records to skip."""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """Alias for page_size (used by some query builders)."""
        return self.page_size
