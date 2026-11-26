"""
Async MongoDB client wrapper using Motor.

THEORY: Why Motor instead of PyMongo?
======================================
PyMongo is synchronous — a blocking database call holds the entire event
loop thread, preventing all other async tasks from running.  For a FastAPI
app that serves many concurrent requests, this is unacceptable.

Motor is MongoDB's official async driver.  It wraps PyMongo's operations
in asyncio coroutines, releasing the event loop thread while waiting for
network I/O.  This allows thousands of concurrent requests to share a
small thread pool efficiently.

CONNECTION POOLING
==================
Motor (like PyMongo) maintains a connection pool — a set of persistent
TCP connections to MongoDB.  Rather than opening a new connection per
request (expensive: TCP handshake + TLS negotiation + MongoDB auth
= ~10–50 ms overhead), requests reuse connections from the pool.

max_pool_size controls how many connections the pool can grow to.
min_pool_size keeps a minimum number of connections warm.
waitQueueTimeoutMS sets how long a request waits for a pool connection
before failing — prevents cascading timeouts.

SINGLETON PATTERN
=================
One MongoClient instance per process.  Motor handles connection pooling
internally.  Creating multiple clients wastes connections and memory.
We use a module-level singleton accessed via get_mongo_client().
"""

from __future__ import annotations

import structlog
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


class MongoClient:
    """
    Thin wrapper around Motor's AsyncIOMotorClient.

    Responsibilities:
      - Lifecycle management (connect / disconnect)
      - Health check (ping)
      - Typed database and collection accessors
      - Centralized configuration from Settings
    """

    def __init__(self) -> None:
        self._client: AsyncIOMotorClient | None = None
        self._db: AsyncIOMotorDatabase | None = None

    async def connect(self) -> None:
        """Open the connection pool.  Call once at startup."""
        settings = get_settings()
        self._client = AsyncIOMotorClient(
            settings.mongodb_uri,
            maxPoolSize=settings.mongodb_max_pool_size,
            minPoolSize=settings.mongodb_min_pool_size,
            # Fail fast if we can't get a connection from the pool
            waitQueueTimeoutMS=5000,
            # Server selection timeout — how long to wait to find a primary
            serverSelectionTimeoutMS=5000,
            # Connection timeout
            connectTimeoutMS=5000,
            # Socket timeout for individual operations
            socketTimeoutMS=10000,
            # App name appears in MongoDB server logs and Atlas metrics
            appName="ekip-api",
        )
        self._db = self._client[settings.mongodb_db_name]
        logger.info(
            "MongoDB client created",
            db=settings.mongodb_db_name,
            max_pool=settings.mongodb_max_pool_size,
        )

    async def disconnect(self) -> None:
        """Close all connections in the pool.  Call at shutdown."""
        if self._client:
            self._client.close()
            self._client = None
            self._db = None
            logger.info("MongoDB client closed")

    async def ping(self) -> None:
        """
        Send a ping command to verify connectivity.

        Raises an exception if MongoDB is unreachable.
        Used by the health check endpoint.
        """
        if not self._client:
            raise RuntimeError("MongoDB client is not connected")
        await self._client.admin.command("ping")

    @property
    def db(self) -> AsyncIOMotorDatabase:
        """Return the application database.  Raises if not connected."""
        if self._db is None:
            raise RuntimeError(
                "MongoDB is not connected. Ensure connect() was called at startup."
            )
        return self._db

    def get_collection(self, name: str):
        """
        Return a named collection from the application database.

        Usage:
            users_col = mongo_client.get_collection("users")
            doc = await users_col.find_one({"email": email})
        """
        return self.db[name]


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_mongo_client: MongoClient | None = None


def get_mongo_client() -> MongoClient:
    """
    Return the application-wide MongoClient singleton.

    Call this function anywhere in the application; do NOT instantiate
    MongoClient directly (would create extra connection pools).
    """
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient()
    return _mongo_client
