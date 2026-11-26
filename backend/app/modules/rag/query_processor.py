"""
Query Processing & Context-Aware Query Rewriter.
Normalizes search queries and resolves conversational coreferences into standalone queries.
"""

from __future__ import annotations

import re
from google import genai
from google.genai import types
import structlog

from app.core.config import get_settings
from app.shared.models.chat import Message

logger = structlog.get_logger(__name__)


class QueryProcessor:
    """
    Cleans incoming user queries and rewrites multi-turn follow-up questions
    into unambiguous standalone queries for vector search.
    """

    def __init__(self, api_key: str | None = None, model_name: str | None = None) -> None:
        settings = get_settings()
        self._key = api_key or settings.gemini_api_key
        self._model = model_name or settings.default_llm_model
        self._client = genai.Client(api_key=self._key)
        self._pronoun_pattern = re.compile(
            r"\b(it|its|they|them|their|this|that|these|those|he|him|his|she|her|also|and|what about|how about|why)\b",
            re.IGNORECASE,
        )

    def clean_query(self, query: str) -> str:
        """Strip control characters and normalize excessive whitespace."""
        normalized = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", query)
        return " ".join(normalized.split()).strip()

    def is_follow_up_likely(self, query: str) -> bool:
        """Heuristic check to determine if query has coreferences or is a follow-up."""
        # Short questions (< 5 words) or questions containing pronouns/connectors
        words = query.strip().split()
        if len(words) <= 4:
            return True
        return bool(self._pronoun_pattern.search(query))

    async def rewrite_query(self, query: str, history: list[Message]) -> str:
        """
        Rewrite a conversational question into a standalone query using recent history.
        If no history exists or query is already standalone, returns original query.
        """
        cleaned = self.clean_query(query)
        if not history or not self.is_follow_up_likely(cleaned):
            return cleaned

        # Take last 4 messages for conversational context
        recent_turns = history[-4:]
        history_formatted = "\n".join(
            f"{msg.role.upper()}: {msg.content}"
            for msg in recent_turns
        )

        prompt = (
            "You are an expert search query reformulation engine.\n"
            "Given the recent conversation history and the user's latest follow-up question, "
            "rewrite the follow-up question into a complete, standalone search query that can be "
            "used to search a knowledge base without any prior context.\n"
            "DO NOT answer the question. Return ONLY the rewritten query text.\n\n"
            f"Conversation History:\n{history_formatted}\n\n"
            f"User Follow-Up: {cleaned}\n\n"
            "Standalone Query:"
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=100,
                ),
            )
            rewritten = (response.text or "").strip()
            if rewritten and len(rewritten) > 2:
                logger.info(
                    "query_rewritten_successfully",
                    original=cleaned,
                    rewritten=rewritten,
                )
                return rewritten
        except Exception as exc:
            logger.warning("query_rewriting_failed_fallback", error=str(exc))

        return cleaned
