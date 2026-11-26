"""
Generic MongoDB repository base class.

THEORY: Repository Pattern
============================
The Repository Pattern separates the data access logic from the business logic.
Instead of writing MongoDB queries inside a service:

  BAD (mixing concerns):
    class AuthService:
        async def login(self, email, password):
            user = await db["users"].find_one({"email": email})  # direct DB access
            ...

  GOOD (Repository pattern):
    class AuthService:
        def __init__(self, user_repo: UserRepository): ...
        async def login(self, email, password):
            user = await self.user_repo.find_by_email(email)     # abstracted

Benefits:
  1. Services don't know about MongoDB query syntax — testable with mock repos
  2. Database migrations/index changes happen in one place
  3. Tenant scoping can be enforced at the repository layer, not scattered

GENERIC TYPING
==============
BaseRepository[T] uses Python generics so the return type of find_by_id()
is exactly T (e.g., User, Organization), not Any.  IDEs give autocomplete,
and mypy catches type mismatches at development time, not at 3 AM in prod.

THE _id → id MAPPING
=====================
MongoDB's primary key field is called '_id'.  Our domain models use 'id'
(no underscore) for clean Python naming.  The repository handles the
translation on every read and write, so domain models and service code
never see '_id'.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

import structlog
from motor.motor_asyncio import AsyncIOMotorCollection

from app.infrastructure.mongodb.client import get_mongo_client

logger = structlog.get_logger(__name__)

T = TypeVar("T")


class BaseRepository(Generic[T]):
    """
    Generic async MongoDB repository.

    Subclass this for each domain entity:
        class UserRepository(BaseRepository[User]):
            def __init__(self):
                super().__init__("users", User)
    """

    def __init__(self, collection_name: str, model_class: type[T]) -> None:
        self._collection_name = collection_name
        self._model_class = model_class

    # -------------------------------------------------------------------------
    # Collection accessor — always uses the live singleton client
    # -------------------------------------------------------------------------

    @property
    def collection(self) -> AsyncIOMotorCollection:
        return get_mongo_client().get_collection(self._collection_name)

    # -------------------------------------------------------------------------
    # Model conversion helpers
    # -------------------------------------------------------------------------

    def _doc_to_model(self, doc: dict[str, Any] | None) -> T | None:
        """
        Convert a raw MongoDB document dict to a domain model instance.

        Remaps '_id' → 'id' and uses Pydantic's model_validate() for safe
        coercion (handles nested objects, datetime parsing, enum coercion).
        """
        if doc is None:
            return None
        mapped = dict(doc)
        mapped["id"] = mapped.pop("_id")
        return self._model_class.model_validate(mapped)  # type: ignore[union-attr]

    def _model_to_doc(self, model: T) -> dict[str, Any]:
        """
        Convert a domain model to a MongoDB document dict.

        Remaps 'id' → '_id' and serializes via Pydantic (handles datetime → isoformat).
        """
        doc = model.model_dump(mode="python")  # type: ignore[union-attr]
        doc["_id"] = doc.pop("id")
        return doc

    def _prepare_insert(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Normalize an insert payload: ensure '_id' exists and timestamps are set.
        Accepts a dict (not a full domain model) for partial inserts.
        """
        doc = dict(data)
        now = datetime.now(UTC)
        doc.setdefault("created_at", now)
        doc.setdefault("updated_at", now)
        return doc

    # -------------------------------------------------------------------------
    # Read operations
    # -------------------------------------------------------------------------

    async def find_by_id(self, id: str) -> T | None:
        """Find a document by its primary key (UUID string)."""
        doc = await self.collection.find_one({"_id": id})
        return self._doc_to_model(doc)

    async def find_one(self, filter_: dict[str, Any]) -> T | None:
        """Find the first document matching *filter_*."""
        doc = await self.collection.find_one(filter_)
        return self._doc_to_model(doc)

    async def find_many(
        self,
        filter_: dict[str, Any],
        skip: int = 0,
        limit: int = 20,
        sort: list[tuple[str, int]] | None = None,
    ) -> list[T]:
        """
        Return a page of documents matching *filter_*.

        Parameters
        ----------
        filter_:    MongoDB query filter.
        skip:       Number of documents to skip (for pagination).
        limit:      Maximum documents to return.
        sort:       List of (field, direction) tuples.  Direction: 1=asc, -1=desc.
        """
        cursor = self.collection.find(filter_).skip(skip).limit(limit)
        if sort:
            cursor = cursor.sort(sort)
        docs = await cursor.to_list(length=limit)
        return [m for doc in docs if (m := self._doc_to_model(doc)) is not None]

    async def count(self, filter_: dict[str, Any]) -> int:
        """Count documents matching *filter_*."""
        return await self.collection.count_documents(filter_)

    async def exists(self, filter_: dict[str, Any]) -> bool:
        """Return True if at least one document matches *filter_*."""
        doc = await self.collection.find_one(filter_, projection={"_id": 1})
        return doc is not None

    # -------------------------------------------------------------------------
    # Write operations
    # -------------------------------------------------------------------------

    async def insert_one(self, document: dict[str, Any]) -> str:
        """
        Insert a document and return its '_id'.

        The caller is responsible for setting '_id' (we don't auto-generate here
        to keep ID strategy in the service layer where it belongs).
        """
        doc = self._prepare_insert(document)
        await self.collection.insert_one(doc)
        logger.debug(
            "Document inserted",
            collection=self._collection_name,
            id=doc.get("_id"),
        )
        return doc["_id"]

    async def update_by_id(
        self,
        id: str,
        update_fields: dict[str, Any],
    ) -> bool:
        """
        Partial update a document by ID.

        Always sets 'updated_at' to now.  Only updates specified fields
        (uses $set — does not replace the whole document).

        Returns True if a document was found and updated.
        """
        update_fields["updated_at"] = datetime.now(UTC)
        result = await self.collection.update_one(
            {"_id": id},
            {"$set": update_fields},
        )
        return result.matched_count > 0

    async def soft_delete(self, id: str) -> bool:
        """
        Mark a document as deleted without removing it from the database.

        WHY soft delete?
        Hard deletes lose audit history.  With soft deletes, we can:
          - Audit when and why something was deleted
          - Recover accidentally deleted data
          - Keep foreign key references intact

        All queries must filter `{"deleted_at": None}` to exclude soft-deleted records.
        The base repository does NOT apply this filter automatically — each repo
        method is explicit about whether it includes deleted records.
        """
        now = datetime.now(UTC)
        result = await self.collection.update_one(
            {"_id": id},
            {"$set": {"deleted_at": now, "updated_at": now}},
        )
        return result.matched_count > 0

    async def hard_delete(self, filter_: dict[str, Any]) -> int:
        """
        Permanently remove documents matching *filter_*.

        USE WITH CAUTION.  Only use for:
          - Refresh tokens (time-limited, cleanup after expiry)
          - Test data teardown
          - GDPR erasure requests

        Returns number of deleted documents.
        """
        result = await self.collection.delete_many(filter_)
        return result.deleted_count
