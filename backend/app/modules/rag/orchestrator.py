"""
RAG Pipeline Orchestrator.
Coordinates query rewriting, hybrid retrieval, context window budgeting,
streaming generation via Gemini, source citation resolution, and conversation persistence.
"""

from __future__ import annotations
from app.core.config import get_settings

import json
import time
from typing import Any, AsyncIterator
import structlog

from app.infrastructure.observability.metrics import (
    record_retrieved_chunks,
    record_tokens,
)
from app.infrastructure.observability.tracing import start_span
from app.modules.conversations.repository import ConversationRepository, MessageRepository
from app.modules.rag.citation_resolver import CitationResolver
from app.modules.rag.context_builder import ContextBuilder
from app.modules.rag.generator import LLMGenerator, MockLLMGenerator
from app.modules.rag.prompt_builder import PromptBuilder
from app.modules.rag.query_processor import QueryProcessor
from app.modules.retrieval.service import RetrievalService
from app.shared.models.chat import Citation, Message

logger = structlog.get_logger(__name__)


class RAGOrchestrator:
    """
    Enterprise RAG pipeline orchestrator executing full question-answering lifecycle:
      1. History retrieval & multi-turn query rewriting.
      2. Multi-stage hybrid vector search (Dense + BM25 + RRF + Cross-Encoder).
      3. Context window compilation with [SOURCE_N] tags and token budgets.
      4. Asynchronous token streaming via Server-Sent Events (SSE).
      5. Strict provenance citation resolution.
      6. Audit metadata & message persistence in MongoDB.
    """

    def __init__(
        self,
        retrieval_service: RetrievalService,
        conversation_repo: ConversationRepository,
        message_repo: MessageRepository,
        generator: LLMGenerator | MockLLMGenerator | None = None,
        query_processor: QueryProcessor | None = None,
        context_builder: ContextBuilder | None = None,
        citation_resolver: CitationResolver | None = None,
        prompt_builder: PromptBuilder | None = None,
    ) -> None:
        self._retrieval = retrieval_service
        self._conversations = conversation_repo
        self._messages = message_repo
        self._generator = generator or LLMGenerator()
        self._query_processor = query_processor or QueryProcessor()
        self._context_builder = context_builder or ContextBuilder()
        self._citation_resolver = citation_resolver or CitationResolver()
        self._prompt_builder = prompt_builder or PromptBuilder()

    async def stream_rag_response(
        self,
        org_id: str,
        user_id: str,
        conversation_id: str,
        kb_id: str,
        user_query: str,
        top_k: int | None = None,
        strategy: str | None = None,
        rerank: bool | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Execute RAG workflow and yield SSE events:
          - {"event": "token", "data": {"content": str}}
          - {"event": "citations", "data": {"citations": list[dict]}}
          - {"event": "metadata", "data": dict}
          - {"event": "done", "data": {}}
        """
        start_time = time.perf_counter()

        # 1. Fetch recent conversation history for memory
        history = await self._messages.get_recent_history(conversation_id, org_id, limit=6)

        # 2. Query Rewriting (Contextual coreference disambiguation)
        search_query = await self._query_processor.rewrite_query(user_query, history)

        # 3. Retrieve relevant chunks
        retrieval_start = time.perf_counter()
        with start_span("ekip.rag.retrieval", {"org_id": org_id, "kb_id": kb_id, "strategy": strategy or "default"}):
            retrieved_chunks = await self._retrieval.retrieve(
                org_id=org_id,
                kb_id=kb_id,
                query=search_query,
                top_k=top_k,
                strategy=strategy,
                rerank=rerank,
            )
        retrieval_ms = round((time.perf_counter() - retrieval_start) * 1000, 2)
        record_retrieved_chunks(org_id, strategy=strategy or "hybrid", count=len(retrieved_chunks))

        # 4. Build Context Window
        context_block = self._context_builder.build_context(retrieved_chunks)

        # 5. Build Grounded Prompt
        prompt = self._prompt_builder.build_user_prompt(
            query=user_query,
            formatted_context=context_block.formatted_context,
            conversation_history=history,
        )

        # 6. Stream tokens from LLM
        generation_start = time.perf_counter()
        accumulated_tokens: list[str] = []

        try:
            stream = self._generator.generate_stream(
                prompt=prompt,
                system_instruction=self._prompt_builder.system_instruction,
            )
            async for token in stream:
                accumulated_tokens.append(token)
                yield {
                    "event": "token",
                    "data": {"content": token},
                }

        except Exception as exc:
            logger.error("rag_generation_streaming_failed", error=str(exc))
            yield {
                "event": "error",
                "data": {"code": "GENERATION_ERROR", "message": str(exc)},
            }
            return

        generation_ms = round((time.perf_counter() - generation_start) * 1000, 2)
        total_ms = round((time.perf_counter() - start_time) * 1000, 2)
        full_answer = "".join(accumulated_tokens)
        record_tokens(
            org_id=org_id,
            model=get_settings().default_llm_model,
            prompt_tokens=len(prompt.split()),
            completion_tokens=len(full_answer.split())
        )

        # 7. Strict Provenance Citation Resolution
        resolved_citations = self._citation_resolver.resolve_citations(
            answer_text=full_answer,
            available_sources=context_block.sources,
        )

        # 8. Yield Citations Event
        yield {
            "event": "citations",
            "data": {
                "citations": [c.model_dump() for c in resolved_citations]
            },
        }

        # 9. Yield Metadata Event
        retrieval_metadata = {
            "retrieval_ms": retrieval_ms,
            "generation_ms": generation_ms,
            "total_ms": total_ms,
            "chunks_retrieved": len(retrieved_chunks),
            "sources_used": len(resolved_citations),
            "search_query": search_query,
        }
        yield {
            "event": "metadata",
            "data": retrieval_metadata,
        }

        # 10. Yield Done Event
        yield {
            "event": "done",
            "data": {},
        }

        # 11. Persist Messages & Update Conversation in MongoDB
        try:
            # User message
            await self._messages.create_message(
                conversation_id=conversation_id,
                org_id=org_id,
                user_id=user_id,
                role="user",
                content=user_query,
            )

            # Assistant message with citations & retrieval metadata
            await self._messages.create_message(
                conversation_id=conversation_id,
                org_id=org_id,
                user_id=user_id,
                role="assistant",
                content=full_answer,
                citations=resolved_citations,
                retrieval_metadata=retrieval_metadata,
            )

            # Touch conversation
            await self._conversations.touch(conversation_id, org_id)

            # Auto-title conversation if still default
            conv = await self._conversations.find_by_id_and_org(conversation_id, org_id)
            if conv and conv.title == "New Conversation":
                words = user_query.strip().split()
                short_title = " ".join(words[:6])
                if len(words) > 6:
                    short_title += "..."
                await self._conversations.update_title(conversation_id, org_id, short_title)

        except Exception as persist_exc:
            logger.error("failed_to_persist_conversation_messages", error=str(persist_exc))
