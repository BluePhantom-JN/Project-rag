"""
LLM Generation Provider & Streaming Interface.
Wraps Google Gemini API for streaming token generation via Server-Sent Events (SSE).
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator
from google import genai
from google.genai import types
import structlog

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


class LLMGenerator:
    """
    Manages text generation and token streaming using the official Google GenAI SDK.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> None:
        settings = get_settings()
        self._key = api_key or settings.gemini_api_key
        self._model = model_name or settings.default_llm_model
        self._temperature = temperature if temperature is not None else settings.llm_temperature
        self._max_tokens = max_output_tokens or settings.llm_max_output_tokens
        self._client = genai.Client(api_key=self._key)

    async def generate_stream(
        self,
        prompt: str,
        system_instruction: str | None = None,
    ) -> AsyncIterator[str]:
        """
        Stream generated tokens chunk-by-chunk using Gemini async streaming.
        """
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            max_output_tokens=self._max_tokens,
            system_instruction=system_instruction,
        )

        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self._model,
                contents=prompt,
                config=config,
            )
            async for response in stream:
                text_chunk = response.text or ""
                if text_chunk:
                    yield text_chunk

        except Exception as exc:
            logger.error("gemini_streaming_generation_failed", error=str(exc))
            raise

    async def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
    ) -> str:
        """Non-streaming generation returning the full response."""
        chunks: list[str] = []
        async for piece in self.generate_stream(prompt, system_instruction):
            chunks.append(piece)
        return "".join(chunks)


class MockLLMGenerator:
    """
    Mock LLM Generator for isolated, deterministic unit and integration tests.
    Yields synthetic grounded answers containing [SOURCE_1] citation references.
    """

    def __init__(self, response_text: str | None = None) -> None:
        self.response_text = response_text or (
            "Based on the provided documentation [SOURCE_1], the requested policy "
            "allows carry forward of up to 10 days of unused leave per calendar year."
        )

    async def generate_stream(
        self,
        prompt: str,
        system_instruction: str | None = None,
    ) -> AsyncIterator[str]:
        # Split into words to simulate streaming chunks
        words = self.response_text.split(" ")
        for i, word in enumerate(words):
            chunk = word if i == len(words) - 1 else word + " "
            await asyncio.sleep(0.001)
            yield chunk

    async def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
    ) -> str:
        return self.response_text
