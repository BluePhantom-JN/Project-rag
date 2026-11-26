"""
Pytest global configuration and fixtures.

Sets required dummy environment variables for tests before any settings are loaded.
This ensures test collection and execution succeed without requiring a real .env file.
"""

from __future__ import annotations

import os

# Set dummy environment variables for pydantic-settings
os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "true"
os.environ["LOG_LEVEL"] = "DEBUG"
os.environ["JWT_SECRET_KEY"] = "test_jwt_secret_key_at_least_32_bytes_long_1234567890abcdef"
os.environ["S3_ACCESS_KEY"] = "test_s3_access_key"
os.environ["S3_SECRET_KEY"] = "test_s3_secret_key"
os.environ["GEMINI_API_KEY"] = "test_gemini_api_key"
os.environ["MONGODB_URI"] = "mongodb://localhost:27017"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["KAFKA_BOOTSTRAP_SERVERS"] = "localhost:9092"
os.environ["QDRANT_HOST"] = "localhost"
