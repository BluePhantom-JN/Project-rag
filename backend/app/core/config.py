"""
Application configuration — single source of truth for all settings.

THEORY: Why Pydantic Settings?
==============================
Twelve-Factor App methodology (factor III) requires strict separation of
configuration from code.  Settings must come from the environment, never
from hardcoded values in source files.

Pydantic Settings does three things for us:
  1. Reads values from environment variables and .env files automatically.
  2. Validates types at *process startup* — a missing GEMINI_API_KEY causes
     an immediate startup failure rather than a runtime crash inside a user
     request.  Fail fast is a core reliability principle.
  3. Provides a typed Python object (no stringly-typed os.getenv() calls
     scattered across the codebase).

The @lru_cache decorator on get_settings() ensures Settings is read once
and reused everywhere.  During testing we can clear the cache and inject a
test-specific settings object without restarting the process.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """
    All application settings sourced from environment variables.

    Fields marked with Field(...) are REQUIRED — the app will refuse to start
    if they are missing.  All others have sensible defaults for local dev.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,  # APP_ENV and app_env are equivalent
        extra="ignore",        # Unknown env vars are silently ignored
    )

    # -------------------------------------------------------------------------
    # Application metadata
    # -------------------------------------------------------------------------
    app_name: str = "Enterprise Knowledge Intelligence Platform"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # -------------------------------------------------------------------------
    # API
    # -------------------------------------------------------------------------
    api_v1_prefix: str = "/api/v1"
    allowed_origins: Annotated[list[str], NoDecode] = Field(default=["http://localhost:4200"])

    # -------------------------------------------------------------------------
    # Security
    # Field(...) means REQUIRED — no default, app refuses to start without it.
    # -------------------------------------------------------------------------
    jwt_secret_key: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    # -------------------------------------------------------------------------
    # MongoDB
    # -------------------------------------------------------------------------
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "ekip"
    mongodb_max_pool_size: int = 10
    mongodb_min_pool_size: int = 2

    # -------------------------------------------------------------------------
    # Qdrant
    # -------------------------------------------------------------------------
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_api_key: str | None = None  # None = no auth (local dev)

    # -------------------------------------------------------------------------
    # Kafka
    # -------------------------------------------------------------------------
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_group_id_prefix: str = "ekip"
    kafka_auto_offset_reset: str = "earliest"

    # -------------------------------------------------------------------------
    # Redis
    # -------------------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 20

    # -------------------------------------------------------------------------
    # Object Storage — MinIO (local) or AWS S3 (production)
    # We use the same S3-compatible API for both.
    # -------------------------------------------------------------------------
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = Field(...)
    s3_secret_key: str = Field(...)
    s3_bucket_name: str = "ekip-documents"
    s3_region: str = "us-east-1"

    # -------------------------------------------------------------------------
    # Google Gemini API
    # WHY keep the key on the backend only?
    # If the key is in the Angular app it appears in the browser's network tab,
    # JavaScript bundle, and browser memory — easily stolen.  The backend acts
    # as a secure proxy; the frontend never touches the key.
    # -------------------------------------------------------------------------
    gemini_api_key: str = Field(...)

    # Embedding configuration
    default_embedding_model: str = "gemini-embedding-001"
    default_embedding_dimensions: int = 768
    embedding_batch_size: int = 100       # Chunks per Gemini embed API call
    embedding_max_concurrency: int = 5    # Max simultaneous embed requests

    # Generation configuration
    default_llm_model: str = "gemini-3.5-flash-lite"
    llm_max_output_tokens: int = 8192
    llm_temperature: float = 0.1  # Low temperature = more deterministic answers

    # -------------------------------------------------------------------------
    # Document processing
    # -------------------------------------------------------------------------
    max_file_size_mb: int = 50
    allowed_file_types: Annotated[list[str], NoDecode] = Field(default=["pdf", "docx", "txt", "csv", "md"])

    # -------------------------------------------------------------------------
    # Retrieval defaults
    # -------------------------------------------------------------------------
    default_retrieval_top_k: int = 10
    default_similarity_threshold: float = 0.7
    # WHY bound conversation history?
    # Including 100 turns of history in every LLM call is expensive and can
    # push the actual question out of the context window.  We keep the last N
    # turns and summarize or drop older history.
    default_conversation_history_window: int = 10

    # -------------------------------------------------------------------------
    # Telemetry
    # -------------------------------------------------------------------------
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_service_name: str = "ekip-api"
    prometheus_enabled: bool = True

    # =========================================================================
    # Validators
    # =========================================================================

    @field_validator("allowed_file_types", mode="before")
    @classmethod
    def _parse_file_types(cls, v: str | list[str]) -> list[str]:
        """Accept 'pdf,docx,txt' CSV string from env vars."""
        if isinstance(v, str):
            return [t.strip().lower() for t in v.split(",") if t.strip()]
        return [t.lower() for t in v]

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, v: str | list[str]) -> list[str]:
        """Accept comma-separated origins from env vars."""
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # =========================================================================
    # Computed properties (not env vars — derived from other settings)
    # =========================================================================

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"

    @property
    def kafka_consumer_group_document_worker(self) -> str:
        return f"{self.kafka_group_id_prefix}-document-worker"

    @property
    def kafka_consumer_group_embedding_worker(self) -> str:
        return f"{self.kafka_group_id_prefix}-embedding-worker"


@lru_cache
def get_settings() -> Settings:
    """
    Return the cached application settings singleton.

    Usage in FastAPI endpoints / services:
        from app.core.config import get_settings
        settings = get_settings()

    Usage in FastAPI Depends:
        def my_route(settings: Settings = Depends(get_settings)):
            ...

    Testing — override the cache:
        from app.core.config import get_settings
        get_settings.cache_clear()
        get_settings.cache_parameters()  # inspect
    """
    return Settings()  # type: ignore[call-arg]


class _SettingsProxy:
    """Convenience proxy to allow `from app.core.config import settings`."""
    def __getattr__(self, name: str):
        return getattr(get_settings(), name)


settings = _SettingsProxy()

