"""
Base abstract class for Agent enterprise tools.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict

from app.modules.agents.schemas import ToolDefinition, ToolExecutionResult


class BaseTool(ABC):
    """Abstract interface defining an executable enterprise tool."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier of the tool."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Detailed description of what the tool accomplishes."""
        pass

    @abstractmethod
    def get_definition(self) -> ToolDefinition:
        """Return parameter specification and schema."""
        pass

    @abstractmethod
    async def execute(self, params: Dict[str, Any], context: Dict[str, Any]) -> ToolExecutionResult:
        """
        Execute tool logic with parameter inputs and tenant context.
        """
        pass
