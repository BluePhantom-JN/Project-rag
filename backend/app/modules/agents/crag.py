"""
Corrective RAG (CRAG) Pipeline.

Evaluates retrieval quality against confidence thresholds:
- High confidence: Uses relevant filtered chunks directly.
- Low/Zero confidence: Executes query transformation/decomposition, performs
  secondary retrieval, and falls back to safe zero-hallucination notices if no
  ground truth facts exist in the knowledge base.
"""

from __future__ import annotations

import json
from typing import Any, List, Optional

import structlog
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.modules.agents.grader import RetrievalGrader
from app.modules.agents.schemas import CRAGResult, RelevanceGrade
from app.modules.retrieval.interface import ScoredChunk

logger = structlog.get_logger(__name__)


class CRAGPipeline:
    """
    Self-correcting retrieval pipeline implementing the Corrective RAG pattern.
    """

    def __init__(
        self,
        grader: Optional[RetrievalGrader] = None,
        model_name: Optional[str] = None
    ):
        self.grader = grader or RetrievalGrader()
        settings = get_settings()
        self.model_name = model_name or settings.default_llm_model
        api_key = settings.gemini_api_key or "dummy-key-for-test"
        self.client = genai.Client(api_key=api_key)

    async def generate_alternative_queries(self, query: str) -> List[str]:
        """
        Transform query into reformulated search variants when initial retrieval fails.
        """
        prompt = (
            "You are an expert search query transformation agent for enterprise RAG.\n"
            "The initial retrieval for the following query returned irrelevant or insufficient context.\n"
            f"Original Query: \"{query}\"\n\n"
            "Generate 2 to 3 alternative, semantically distinct search queries that:\n"
            "1. Clarify ambiguous pronouns or domain jargon.\n"
            "2. Break down compound questions into fundamental concept terms.\n"
            "3. Use standard technical terminology.\n\n"
            "Respond strictly in JSON format as a list of strings:\n"
            "[\"query variant 1\", \"query variant 2\", \"query variant 3\"]"
        )

        try:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2
            )
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )

            raw_text = response.text or "[]"
            variants = json.loads(raw_text)
            if isinstance(variants, list) and variants:
                return [str(v).strip() for v in variants if str(v).strip()]
        except Exception as exc:
            logger.warning("Query transformation LLM failed, using fallback rule", error=str(exc))

        # Heuristic query expansion fallback
        words = query.strip().split()
        if len(words) > 2:
            return [
                " ".join(words[: len(words) // 2]),
                f"overview of {query}",
                query.replace("how to", "").replace("what is", "").strip(),
            ]
        return [f"documentation for {query}"]

    async def evaluate_and_correct(
        self,
        query: str,
        initial_chunks: List[ScoredChunk],
        retrieval_service: Optional[Any] = None,
        org_id: Optional[str] = None,
        kb_id: Optional[str] = None,
        confidence_threshold: float = 0.4,
    ) -> CRAGResult:
        """
        Execute Corrective RAG evaluation and dynamic self-correction:
        1. Grade initial retrieved chunks.
        2. Calculate relevance ratio.
        3. If sufficient relevant chunks exist, return filtered set.
        4. If insufficient/irrelevant, transform query & attempt secondary retrieval.
        5. If still no relevant context, formulate verified zero-hallucination fallback.
        """
        # 1. Grade initial chunks
        graded_chunks = await self.grader.grade_chunks(query, initial_chunks)
        relevant_chunks = [
            gc.chunk for gc in graded_chunks
            if gc.grade in (RelevanceGrade.RELEVANT, RelevanceGrade.AMBIGUOUS)
            and gc.relevance_score >= 0.5
        ]

        total_retrieved = len(initial_chunks)
        relevance_ratio = len(relevant_chunks) / total_retrieved if total_retrieved > 0 else 0.0

        # High Confidence Path: Adequate context found
        if total_retrieved > 0 and (relevance_ratio >= confidence_threshold or len(relevant_chunks) >= 2):
            return CRAGResult(
                query=query,
                relevance_ratio=relevance_ratio,
                graded_chunks=graded_chunks,
                filtered_chunks=relevant_chunks,
                query_transformed=False,
                alternative_queries=[]
            )

        # Low Confidence / Ambiguous Path: Trigger Query Reformulation
        alt_queries = await self.generate_alternative_queries(query)
        secondary_chunks: List[ScoredChunk] = []

        if retrieval_service and org_id and kb_id and alt_queries:
            logger.info("CRAG triggered secondary retrieval with alternative query", alt_queries=alt_queries)
            for alt_q in alt_queries[:2]:
                try:
                    res = await retrieval_service.retrieve(
                        org_id=org_id,
                        kb_id=kb_id,
                        query=alt_q,
                        top_k=5
                    )
                    if res:
                        secondary_chunks.extend(res)
                except Exception as exc:
                    logger.warning("Secondary retrieval failed for query variant", alt_q=alt_q, error=str(exc))

        # Grade secondary chunks if retrieved
        if secondary_chunks:
            # Deduplicate by chunk_id
            seen_ids = set()
            unique_secondary = []
            for c in secondary_chunks:
                if c.chunk_id not in seen_ids:
                    seen_ids.add(c.chunk_id)
                    unique_secondary.append(c)

            graded_secondary = await self.grader.grade_chunks(query, unique_secondary)
            sec_relevant = [
                gc.chunk for gc in graded_secondary
                if gc.grade == RelevanceGrade.RELEVANT and gc.relevance_score >= 0.5
            ]

            if sec_relevant:
                return CRAGResult(
                    query=query,
                    relevance_ratio=len(sec_relevant) / len(unique_secondary),
                    graded_chunks=graded_secondary,
                    filtered_chunks=sec_relevant,
                    query_transformed=True,
                    alternative_queries=alt_queries
                )

        # Zero Relevant Chunks Fallback
        fallback_msg = (
            "I could not locate any verified factual information matching your inquiry in the "
            "internal knowledge base. To prevent hallucination, I have not generated an ungrounded answer. "
            "Please try refining your question or verify that relevant documents have been uploaded."
        )

        return CRAGResult(
            query=query,
            relevance_ratio=0.0,
            graded_chunks=graded_chunks,
            filtered_chunks=[],
            query_transformed=True,
            alternative_queries=alt_queries,
            fallback_message=fallback_msg
        )
