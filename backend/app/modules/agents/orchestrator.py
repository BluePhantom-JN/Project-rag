"""
Enterprise Agentic RAG Orchestrator.

Orchestrates the intelligent agent lifecycle:
1. Intent Classification via QueryRouter (Direct chat vs Retrieval vs Tool vs Summarization).
2. Enterprise Tool dispatch & execution via ToolRegistry.
3. Corrective RAG (CRAG) pipeline with Self-RAG retrieval grading.
4. Autonomous query reformulation and multi-step fallback to prevent hallucinations.
5. Grounded synthesis with strict citation provenance.
6. SSE event streaming for real-time Agent UI feedback.
"""

from __future__ import annotations
from app.core.config import get_settings

import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import structlog

from app.infrastructure.observability.metrics import (
    record_retrieved_chunks,
    record_tokens,
)
from app.infrastructure.observability.tracing import start_span
from app.modules.agents.crag import CRAGPipeline
from app.modules.agents.router import QueryRouter
from app.modules.agents.schemas import QueryIntent, RoutingDecision
from app.modules.agents.tools.document_stats import DocumentStatsTool
from app.modules.agents.tools.evaluation_stats import EvaluationStatsTool
from app.modules.agents.tools.registry import ToolRegistry
from app.modules.conversations.repository import ConversationRepository, MessageRepository
from app.modules.rag.citation_resolver import CitationResolver
from app.modules.rag.context_builder import ContextBuilder
from app.modules.rag.generator import LLMGenerator, MockLLMGenerator
from app.modules.rag.prompt_builder import PromptBuilder
from app.modules.retrieval.service import RetrievalService
from app.shared.models.chat import Citation, Message

logger = structlog.get_logger(__name__)


class AgentOrchestrator:
    """
    Coordinates Agentic workflows, tool routing, Self-RAG grading, and CRAG self-correction.
    """

    def __init__(
        self,
        retrieval_service: RetrievalService,
        router: Optional[QueryRouter] = None,
        crag_pipeline: Optional[CRAGPipeline] = None,
        tool_registry: Optional[ToolRegistry] = None,
        generator: Optional[LLMGenerator | MockLLMGenerator] = None,
        context_builder: Optional[ContextBuilder] = None,
        citation_resolver: Optional[CitationResolver] = None,
        prompt_builder: Optional[PromptBuilder] = None,
        conversation_repo: Optional[ConversationRepository] = None,
        message_repo: Optional[MessageRepository] = None,
    ) -> None:
        self._retrieval = retrieval_service
        self._router = router or QueryRouter()
        self._crag = crag_pipeline or CRAGPipeline()
        self._generator = generator or LLMGenerator()
        self._context_builder = context_builder or ContextBuilder()
        self._citation_resolver = citation_resolver or CitationResolver()
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._conversations = conversation_repo or ConversationRepository()
        self._messages = message_repo or MessageRepository()

        # Initialize and register tools
        if tool_registry is not None:
            self._tools = tool_registry
        else:
            self._tools = ToolRegistry()
            self._tools.register(DocumentStatsTool())
            self._tools.register(EvaluationStatsTool())

    async def stream_agent_response(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        user_query: str,
        conversation_id: Optional[str] = None,
        top_k: Optional[int] = None,
        strategy: Optional[str] = None,
        rerank: Optional[bool] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Execute full agentic lifecycle and yield SSE-compliant event objects.
        """
        start_time = time.perf_counter()

        # Step 1: Routing & Intent Classification
        yield {
            "event": "routing_start",
            "data": {"query": user_query}
        }

        with start_span("ekip.agent.routing", {"org_id": org_id, "query": user_query[:100]}):
            decision: RoutingDecision = await self._router.classify_and_route(user_query)

        yield {
            "event": "routing_decision",
            "data": decision.model_dump()
        }

        # Step 2: Route by Intent
        if decision.intent == QueryIntent.TOOL_EXECUTION:
            async for evt in self._handle_tool_execution(
                org_id=org_id,
                user_id=user_id,
                kb_id=kb_id,
                user_query=user_query,
                decision=decision,
                conversation_id=conversation_id,
                start_time=start_time
            ):
                yield evt
            return

        if decision.intent == QueryIntent.DIRECT_CONVERSATION:
            async for evt in self._handle_direct_conversation(
                org_id=org_id,
                user_id=user_id,
                user_query=user_query,
                conversation_id=conversation_id,
                start_time=start_time
            ):
                yield evt
            return

        # Intent is KNOWLEDGE_RETRIEVAL or SUMMARIZATION -> Corrective RAG Flow
        async for evt in self._handle_crag_retrieval(
            org_id=org_id,
            user_id=user_id,
            kb_id=kb_id,
            user_query=user_query,
            conversation_id=conversation_id,
            top_k=top_k,
            strategy=strategy,
            rerank=rerank,
            start_time=start_time
        ):
            yield evt

    async def _handle_tool_execution(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        user_query: str,
        decision: RoutingDecision,
        conversation_id: Optional[str],
        start_time: float,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Executes enterprise tools and returns formatted answers."""
        tool_name = decision.suggested_tool or "document_stats"
        yield {
            "event": "tool_start",
            "data": {"tool_name": tool_name, "query": user_query}
        }

        with start_span("ekip.agent.tool_execution", {"tool_name": tool_name, "org_id": org_id}):
            res = await self._tools.execute(
                tool_name=tool_name,
                params={"kb_id": kb_id},
                context={"org_id": org_id, "kb_id": kb_id, "user_id": user_id}
            )

        yield {
            "event": "tool_result",
            "data": res.model_dump()
        }

        # Synthesize conversational response based on tool result
        if res.success:
            content = f"### System Information ({res.tool_name})\n\n```json\n{json.dumps(res.output, indent=2)}\n```"
        else:
            content = f"Could not execute `{res.tool_name}`: {res.error}"

        yield {
            "event": "token",
            "data": {"content": content}
        }

        total_ms = round((time.perf_counter() - start_time) * 1000, 2)
        yield {
            "event": "metadata",
            "data": {
                "total_duration_ms": total_ms,
                "intent": decision.intent.value,
                "tool_used": tool_name
            }
        }
        yield {"event": "done", "data": {}}

    async def _handle_direct_conversation(
        self,
        org_id: str,
        user_id: str,
        user_query: str,
        conversation_id: Optional[str],
        start_time: float,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Handles conversational chit-chat directly without vector database retrieval."""
        prompt = (
            "You are the Enterprise Knowledge Intelligence Platform (EKIP) AI Assistant.\n"
            "Respond politely, professionally, and concisely to the user's greeting or inquiry.\n\n"
            f"User: {user_query}"
        )

        accumulated = []
        try:
            stream = self._generator.generate_stream(
                prompt=prompt,
                system_instruction="You are a helpful, professional enterprise AI assistant."
            )
            async for token in stream:
                accumulated.append(token)
                yield {
                    "event": "token",
                    "data": {"content": token}
                }
        except Exception as exc:
            logger.error("Direct conversation streaming error", error=str(exc))
            fallback_text = "Hello! I am your Enterprise AI Assistant. How can I help you today?"
            yield {"event": "token", "data": {"content": fallback_text}}
            accumulated.append(fallback_text)

        total_ms = round((time.perf_counter() - start_time) * 1000, 2)
        yield {
            "event": "metadata",
            "data": {
                "total_duration_ms": total_ms,
                "intent": QueryIntent.DIRECT_CONVERSATION.value,
                "bypassed_retrieval": True
            }
        }
        yield {"event": "done", "data": {}}

    async def _handle_crag_retrieval(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        user_query: str,
        conversation_id: Optional[str],
        top_k: Optional[int],
        strategy: Optional[str],
        rerank: Optional[bool],
        start_time: float,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Handles knowledge retrieval with Self-RAG grading and Corrective RAG."""
        # 1. Initial Retrieval
        yield {
            "event": "crag_start",
            "data": {"query": user_query, "kb_id": kb_id}
        }

        with start_span("ekip.agent.initial_retrieval", {"org_id": org_id, "kb_id": kb_id}):
            initial_chunks = await self._retrieval.retrieve(
                org_id=org_id,
                kb_id=kb_id,
                query=user_query,
                top_k=top_k or 5,
                strategy=strategy,
                rerank=rerank
            )

        # 2. Corrective RAG Evaluation & Self-Correction
        with start_span("ekip.agent.crag_eval", {"chunk_count": len(initial_chunks)}):
            crag_result = await self._crag.evaluate_and_correct(
                query=user_query,
                initial_chunks=initial_chunks,
                retrieval_service=self._retrieval,
                org_id=org_id,
                kb_id=kb_id,
            )

        yield {
            "event": "crag_result",
            "data": {
                "relevance_ratio": crag_result.relevance_ratio,
                "query_transformed": crag_result.query_transformed,
                "alternative_queries": crag_result.alternative_queries,
                "filtered_chunk_count": len(crag_result.filtered_chunks)
            }
        }

        # 3. Check for Fallback Message (Zero relevant documents found)
        if crag_result.fallback_message and not crag_result.filtered_chunks:
            yield {
                "event": "token",
                "data": {"content": crag_result.fallback_message}
            }
            yield {
                "event": "citations",
                "data": {"citations": []}
            }
            yield {
                "event": "metadata",
                "data": {
                    "total_duration_ms": round((time.perf_counter() - start_time) * 1000, 2),
                    "intent": QueryIntent.KNOWLEDGE_RETRIEVAL.value,
                    "zero_hallucination_fallback": True
                }
            }
            yield {"event": "done", "data": {}}
            return

        # 4. Context Assembly & Grounded Generation
        context_block = self._context_builder.build_context(crag_result.filtered_chunks)
        prompt = self._prompt_builder.build_user_prompt(
            query=user_query,
            formatted_context=context_block.formatted_context,
            conversation_history=[]
        )

        accumulated_tokens: List[str] = []
        try:
            stream = self._generator.generate_stream(
                prompt=prompt,
                system_instruction=self._prompt_builder.system_instruction
            )
            async for token in stream:
                accumulated_tokens.append(token)
                yield {
                    "event": "token",
                    "data": {"content": token}
                }
        except Exception as exc:
            logger.error("Agent generation streaming failed", error=str(exc))
            yield {
                "event": "error",
                "data": {"code": "GENERATION_ERROR", "message": str(exc)}
            }
            return

        full_answer = "".join(accumulated_tokens)
        record_tokens(
            org_id=org_id,
            model=get_settings().default_llm_model,
            prompt_tokens=len(prompt.split()),
            completion_tokens=len(full_answer.split())
        )

        # 5. Provenance Citations
        citations = self._citation_resolver.resolve_citations(
            answer_text=full_answer,
            available_sources=context_block.sources
        )

        yield {
            "event": "citations",
            "data": {"citations": [c.model_dump() for c in citations]}
        }

        total_ms = round((time.perf_counter() - start_time) * 1000, 2)
        yield {
            "event": "metadata",
            "data": {
                "total_duration_ms": total_ms,
                "intent": QueryIntent.KNOWLEDGE_RETRIEVAL.value,
                "chunks_used": len(crag_result.filtered_chunks),
                "query_transformed": crag_result.query_transformed
            }
        }
        yield {"event": "done", "data": {}}

    async def execute(
        self,
        org_id: str,
        user_id: str,
        kb_id: str,
        user_query: str,
        conversation_id: Optional[str] = None,
        top_k: Optional[int] = None,
        strategy: Optional[str] = None,
        rerank: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Synchronous/REST execution of agentic workflow collecting all events into a unified response.
        """
        tokens: List[str] = []
        citations: List[Dict[str, Any]] = []
        metadata: Dict[str, Any] = {}
        routing: Dict[str, Any] = {}
        crag: Dict[str, Any] = {}
        tool_res: Optional[Dict[str, Any]] = None

        async for evt in self.stream_agent_response(
            org_id=org_id,
            user_id=user_id,
            kb_id=kb_id,
            user_query=user_query,
            conversation_id=conversation_id,
            top_k=top_k,
            strategy=strategy,
            rerank=rerank
        ):
            event_type = evt.get("event")
            data = evt.get("data", {})

            if event_type == "token":
                tokens.append(data.get("content", ""))
            elif event_type == "citations":
                citations = data.get("citations", [])
            elif event_type == "metadata":
                metadata = data
            elif event_type == "routing_decision":
                routing = data
            elif event_type == "crag_result":
                crag = data
            elif event_type == "tool_result":
                tool_res = data

        return {
            "answer": "".join(tokens),
            "citations": citations,
            "metadata": metadata,
            "routing": routing,
            "crag": crag,
            "tool_execution": tool_res
        }
