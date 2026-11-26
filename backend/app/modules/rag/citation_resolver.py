"""
Citation Resolver.
Extracts [SOURCE_N] markers from generated answers and matches them against verified retrieval metadata.
"""

from __future__ import annotations

import re
from app.shared.models.chat import Citation


class CitationResolver:
    """
    Extracts citation references from LLM-generated text and resolves them
    against the actual sources present in the prompt context.

    CRITICAL ARCHITECTURAL GUARANTEE:
    Citations are NEVER accepted blindly from the LLM. The LLM produces
    ordinal source markers like '[SOURCE_1]'. The CitationResolver maps these
    directly back to verified chunk IDs, document IDs, and file names from
    retrieval metadata.
    """

    def __init__(self) -> None:
        self._pattern = re.compile(r"\[SOURCE_(\d+)\]", re.IGNORECASE)

    def resolve_citations(
        self,
        answer_text: str,
        available_sources: list[Citation],
    ) -> list[Citation]:
        """
        Extract referenced citation markers from text and return matched Citations.
        If the model cited [SOURCE_1] and [SOURCE_3], returns citations with index 1 and 3.
        """
        if not available_sources or not answer_text:
            return []

        # Find all cited indices in answer text
        raw_matches = self._pattern.findall(answer_text)
        cited_indices = {int(m) for m in raw_matches}

        source_map = {s.citation_index: s for s in available_sources}

        # Resolve citations preserving original appearance order
        resolved: list[Citation] = []
        seen_indices: set[int] = set()

        for m in raw_matches:
            idx = int(m)
            if idx in source_map and idx not in seen_indices:
                resolved.append(source_map[idx])
                seen_indices.add(idx)

        # If model used sources without explicitly placing brackets, but sources were provided,
        # return top available sources as fallback references if resolved list is empty
        if not resolved and available_sources:
            # Fallback to top-ranked chunk
            return [available_sources[0]]

        return resolved
