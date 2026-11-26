"""
RAG Module: context building, citation resolving, query processing, prompting, and orchestrating.
"""

from app.modules.rag.citation_resolver import CitationResolver
from app.modules.rag.context_builder import ContextBlock, ContextBuilder
from app.modules.rag.generator import LLMGenerator, MockLLMGenerator
from app.modules.rag.orchestrator import RAGOrchestrator
from app.modules.rag.prompt_builder import DEFAULT_SYSTEM_PROMPT, PromptBuilder
from app.modules.rag.query_processor import QueryProcessor

__all__ = [
    "ContextBlock",
    "ContextBuilder",
    "CitationResolver",
    "QueryProcessor",
    "PromptBuilder",
    "DEFAULT_SYSTEM_PROMPT",
    "LLMGenerator",
    "MockLLMGenerator",
    "RAGOrchestrator",
]
