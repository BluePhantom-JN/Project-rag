"""
Self-RAG Document Relevance Grader.

Evaluates the relevance of retrieved document chunks against the user query.
Classifies chunks into RELEVANT, AMBIGUOUS, or IRRELEVANT, filtering out
hallucination-inducing noise before context assembly.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import List, Optional

import structlog
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.modules.agents.schemas import GradedChunk, RelevanceGrade
from app.modules.retrieval.interface import ScoredChunk

logger = structlog.get_logger(__name__)


class RetrievalGrader:
    """
    Evaluates semantic alignment between retrieved chunks and user inquiries.
    Implements Self-RAG grading mechanism with LLM scoring and heuristic fallbacks.
    """

    def __init__(self, model_name: Optional[str] = None):
        settings = get_settings()
        self.model_name = model_name or settings.default_llm_model
        api_key = settings.gemini_api_key or "dummy-key-for-test"
        self.client = genai.Client(api_key=api_key)

    async def grade_chunk(self, query: str, chunk: ScoredChunk) -> GradedChunk:
        """
        Evaluate a single chunk's relevance to the user query.
        """
        # Heuristic fast check: token overlap
        query_words = set(re.findall(r"\w{3,}", query.lower()))
        chunk_words = set(re.findall(r"\w{3,}", chunk.content.lower()))
        overlap_count = len(query_words.intersection(chunk_words))
        overlap_ratio = overlap_count / max(len(query_words), 1)

        prompt = (
            "You are a strict retrieval relevance grader for an enterprise AI system.\n"
            "Assess whether the retrieved document chunk contains facts, instructions, or context "
            "directly relevant to answering the user's query.\n\n"
            f"User Query: \"{query}\"\n\n"
            f"Retrieved Chunk Content:\n\"\"\"{chunk.content[:2000]}\"\"\"\n\n"
            "Grade criteria:\n"
            "- relevant: The chunk directly addresses the query or provides essential factual context.\n"
            "- ambiguous: The chunk touches on related concepts but does not directly answer the inquiry.\n"
            "- irrelevant: The chunk has no helpful semantic connection to the inquiry.\n\n"
            "Respond strictly in JSON format with keys:\n"
            "\"grade\": string ('relevant', 'ambiguous', or 'irrelevant'),\n"
            "\"relevance_score\": float (0.0 to 1.0),\n"
            "\"reasoning\": string (concise explanation)"
        )

        try:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0
            )
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )

            raw_text = response.text or "{}"
            parsed = json.loads(raw_text)

            grade_str = parsed.get("grade", "relevant").lower()
            if grade_str in RelevanceGrade._value2member_map_:
                grade = RelevanceGrade(grade_str)
            else:
                grade = RelevanceGrade.RELEVANT if overlap_ratio > 0.2 else RelevanceGrade.AMBIGUOUS

            relevance_score = float(parsed.get("relevance_score", 0.8))
            reasoning = str(parsed.get("reasoning", "LLM graded relevance"))

            return GradedChunk(
                chunk=chunk,
                grade=grade,
                relevance_score=relevance_score,
                reasoning=reasoning
            )

        except Exception as exc:
            logger.warning("LLM grading failed; employing heuristic fallback", error=str(exc))
            # Deterministic heuristic fallback
            if overlap_ratio >= 0.35:
                grade = RelevanceGrade.RELEVANT
                score = min(1.0, 0.6 + overlap_ratio * 0.4)
                reason = f"Heuristic overlap ({overlap_count} matching query terms)"
            elif overlap_ratio >= 0.15:
                grade = RelevanceGrade.AMBIGUOUS
                score = 0.5
                reason = f"Heuristic moderate overlap ({overlap_count} terms)"
            else:
                grade = RelevanceGrade.IRRELEVANT
                score = 0.1
                reason = f"Heuristic minimal overlap ({overlap_count} terms)"

            return GradedChunk(
                chunk=chunk,
                grade=grade,
                relevance_score=score,
                reasoning=reason
            )

    async def grade_chunks(
        self,
        query: str,
        chunks: List[ScoredChunk]
    ) -> List[GradedChunk]:
        """
        Evaluate multiple chunks in parallel.
        """
        if not chunks:
            return []

        tasks = [self.grade_chunk(query, chunk) for chunk in chunks]
        graded_chunks = await asyncio.gather(*tasks, return_exceptions=False)
        return graded_chunks

    @staticmethod
    def filter_relevant(
        graded_chunks: List[GradedChunk],
        min_score: float = 0.5,
        allow_ambiguous: bool = True
    ) -> List[ScoredChunk]:
        """
        Filter out irrelevant chunks based on grade and minimum confidence score.
        """
        accepted = []
        for gc in graded_chunks:
            if gc.grade == RelevanceGrade.RELEVANT and gc.relevance_score >= min_score:
                accepted.append(gc.chunk)
            elif allow_ambiguous and gc.grade == RelevanceGrade.AMBIGUOUS and gc.relevance_score >= 0.65:
                accepted.append(gc.chunk)
        return accepted
