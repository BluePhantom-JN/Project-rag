"""
Intent Classifier & Adaptive Query Router.

Analyzes user input to dynamically route queries to:
  1. KNOWLEDGE_RETRIEVAL (Vector + Lexical search)
  2. DIRECT_CONVERSATION (Direct conversational response, bypassing retrieval)
  3. SUMMARIZATION (Broad document collection synthesis)
  4. TOOL_EXECUTION (Enterprise tools & operational metrics)
"""

from __future__ import annotations

import json
import re
from typing import Optional

import structlog
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.modules.agents.schemas import QueryIntent, RoutingDecision

logger = structlog.get_logger(__name__)

GREETING_PATTERNS = [
    r"^(hi|hello|hey|good\s+(morning|afternoon|evening|day)|greetings)\b",
    r"^(thanks|thank\s+you|thx|appreciate\s+it)\b",
    r"^(bye|goodbye|see\s+you|farewell)\b",
    r"^(who\s+are\s+you|what\s+can\s+you\s+do|help|what\s+is\s+your\s+name)\b",
]

TOOL_PATTERNS = [
    (r"\b(how\s+many\s+documents|document\s+count|total\s+chunks|kb\s+stats|knowledge\s+base\s+stats)\b", "document_stats"),
    (r"\b(evaluation\s+score|eval\s+metrics|benchmark\s+history|pass\s+rate|accuracy\s+score)\b", "evaluation_stats"),
]


class QueryRouter:
    """Classifies user query intent and routes to optimal processing path."""

    def __init__(self, model_name: Optional[str] = None):
        settings = get_settings()
        self.model_name = model_name or settings.default_llm_model
        api_key = settings.gemini_api_key or "dummy-key-for-test"
        self.client = genai.Client(api_key=api_key)

    async def classify_and_route(self, query: str) -> RoutingDecision:
        """
        Classify intent using hybrid fast heuristic rules + Gemini fallback.
        """
        clean_q = query.strip().lower()

        # 1. Fast Heuristic Check: Greetings & Chit-chat
        for pattern in GREETING_PATTERNS:
            if re.search(pattern, clean_q):
                return RoutingDecision(
                    intent=QueryIntent.DIRECT_CONVERSATION,
                    confidence=0.98,
                    reasoning="Heuristic greeting/conversational pattern matched."
                )

        # 2. Fast Heuristic Check: Tool Execution
        for pattern, tool_name in TOOL_PATTERNS:
            if re.search(pattern, clean_q):
                return RoutingDecision(
                    intent=QueryIntent.TOOL_EXECUTION,
                    confidence=0.95,
                    reasoning=f"Matched enterprise tool pattern for {tool_name}.",
                    suggested_tool=tool_name
                )

        # 3. LLM Intent Classifier for nuanced queries
        prompt = (
            "You are an expert AI intent router for an enterprise RAG platform.\n"
            "Classify the user's inquiry into exactly one of these categories:\n"
            "- knowledge_retrieval: The user is asking a domain question that requires searching internal documents, architecture specs, or company policies.\n"
            "- direct_conversation: General conversation, greetings, coding assistance, or creative tasks not requiring proprietary company docs.\n"
            "- summarization: The user explicitly requests an executive summary or overview of the entire knowledge base.\n"
            "- tool_execution: The user wants to check system statistics, document counts, or evaluation metrics.\n\n"
            f"User Query: \"{query}\"\n\n"
            "Respond strictly in JSON format with keys:\n"
            "\"intent\": string ('knowledge_retrieval', 'direct_conversation', 'summarization', or 'tool_execution'),\n"
            "\"confidence\": float (0.0 to 1.0),\n"
            "\"reasoning\": string (brief explanation)"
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
            intent_str = parsed.get("intent", "knowledge_retrieval")
            intent = QueryIntent(intent_str) if intent_str in QueryIntent._value2member_map_ else QueryIntent.KNOWLEDGE_RETRIEVAL
            confidence = float(parsed.get("confidence", 0.9))
            reasoning = str(parsed.get("reasoning", "LLM intent classification"))

            return RoutingDecision(
                intent=intent,
                confidence=confidence,
                reasoning=reasoning
            )

        except Exception as exc:
            logger.warning("LLM router classification failed; defaulting to knowledge_retrieval", error=str(exc))
            # Safe default for RAG platform is to search internal documents
            return RoutingDecision(
                intent=QueryIntent.KNOWLEDGE_RETRIEVAL,
                confidence=0.7,
                reasoning=f"Fallback default after router error: {exc}"
            )
