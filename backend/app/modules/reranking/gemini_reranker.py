"""
Gemini LLM-based Cross-Encoder Reranker.
Uses Google Gemini API to jointly evaluate query-passage relevance with calibrated scoring.
"""

from __future__ import annotations

import json
from typing import Any
from google import genai
from google.genai import types
import structlog

from app.core.config import get_settings
from app.modules.reranking.interface import Reranker
from app.modules.retrieval.interface import ScoredChunk

logger = structlog.get_logger(__name__)


class GeminiReranker(Reranker):
    """
    Reranks candidate chunks using Google Gemini with structured JSON output.
    Gracefully degrades to original retrieval ranking if API errors or timeouts occur.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
    ) -> None:
        settings = get_settings()
        self._key = api_key or settings.gemini_api_key
        self._model = model_name or settings.default_llm_model
        self._client = genai.Client(api_key=self._key)

    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        top_k: int | None = None,
    ) -> list[ScoredChunk]:
        if not chunks:
            return []

        limit = top_k if top_k is not None else len(chunks)

        # Build prompt listing passages by index
        passages_text = "\n\n".join(
            f"[{idx}] {chunk.content[:600]}"
            for idx, chunk in enumerate(chunks)
        )

        prompt = (
            f"You are an expert search relevance evaluator.\n"
            f"Query: {query}\n\n"
            f"Evaluate each of the following candidate passages for relevance to the query.\n"
            f"Score each passage from 0.0 (irrelevant) to 1.0 (directly answers or highly relevant).\n"
            f"Return ONLY a JSON array of objects with 'index' (int) and 'score' (float between 0.0 and 1.0).\n\n"
            f"Passages:\n{passages_text}"
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )

            raw_text = response.text or "[]"
            scores_data: list[dict[str, Any]] = json.loads(raw_text)
            score_map = {item["index"]: float(item["score"]) for item in scores_data if "index" in item and "score" in item}

            reranked: list[ScoredChunk] = []
            for idx, chunk in enumerate(chunks):
                assigned_score = score_map.get(idx, chunk.score)
                updated = chunk.model_copy(
                    update={
                        "rerank_score": assigned_score,
                        "score": assigned_score,
                    }
                )
                reranked.append(updated)

            # Sort descending by rerank_score
            reranked.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)
            logger.info("gemini_reranking_successful", chunk_count=len(chunks))
            return reranked[:limit]

        except Exception as exc:
            logger.warning(
                "gemini_reranking_failed_fallback_to_original",
                error=str(exc),
                chunk_count=len(chunks),
            )
            # Graceful degradation: return original chunks up to limit
            return chunks[:limit]
