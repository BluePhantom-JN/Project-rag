"""
Prompt Builder & System Instructions.
Constructs grounded, citation-enforcing prompts for RAG generation.
"""

from __future__ import annotations

from app.shared.models.chat import Message


DEFAULT_SYSTEM_PROMPT = (
    "You are an enterprise AI knowledge assistant for the Enterprise Knowledge Intelligence Platform (EKIP).\n"
    "Your objective is to answer the user's question truthfully, accurately, and concisely using ONLY the provided source passages.\n\n"
    "STRICT GROUNDING & CITATION RULES:\n"
    "1. Base your answer strictly on the facts present in the Context Sources.\n"
    "2. Whenever you state a claim, fact, policy rule, date, or metric, you MUST cite the source marker that supports it, e.g. [SOURCE_1] or [SOURCE_2].\n"
    "3. Place citation markers directly following the sentence or clause they support.\n"
    "4. If the provided sources do not contain sufficient evidence to answer the question, explicitly state: 'The provided documents do not contain sufficient information to answer this question.' Do not fabricate details.\n"
    "5. Be direct, professional, and clear."
)


class PromptBuilder:
    """Formats system instructions and user context prompts for RAG."""

    def __init__(self, system_instruction: str | None = None) -> None:
        self.system_instruction = system_instruction or DEFAULT_SYSTEM_PROMPT

    def build_user_prompt(
        self,
        query: str,
        formatted_context: str,
        conversation_history: list[Message] | None = None,
    ) -> str:
        prompt_parts: list[str] = [
            f"=== CONTEXT SOURCES ===\n{formatted_context}\n======================="
        ]

        if conversation_history:
            # Format last few messages (excluding system)
            history_lines: list[str] = []
            for msg in conversation_history[-6:]:
                role_label = "User" if msg.role == "user" else "Assistant"
                history_lines.append(f"{role_label}: {msg.content}")

            if history_lines:
                history_text = "\n".join(history_lines)
                prompt_parts.append(f"=== CONVERSATION HISTORY ===\n{history_text}\n============================")

        prompt_parts.append(f"=== QUESTION ===\n{query}\n================")
        prompt_parts.append("Answer (with [SOURCE_N] citations):")

        return "\n\n".join(prompt_parts)
