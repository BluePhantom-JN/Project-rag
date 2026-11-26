"""
Central registry managing discovery and dispatch of enterprise tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import structlog

from app.modules.agents.schemas import ToolDefinition, ToolExecutionResult
from app.modules.agents.tools.base import BaseTool

logger = structlog.get_logger(__name__)


class ToolRegistry:
    """Registry pattern holding all registered agent tools."""

    def __init__(self) -> None:
        self._tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a new enterprise tool."""
        self._tools[tool.name] = tool
        logger.info("Registered agent tool", tool_name=tool.name)

    def get(self, name: str) -> Optional[BaseTool]:
        """Retrieve tool by name."""
        return self._tools.get(name)

    def list_definitions(self) -> List[ToolDefinition]:
        """Return definitions for all registered tools."""
        return [tool.get_definition() for tool in self._tools.values()]

    async def execute(
        self,
        tool_name: str,
        params: Dict[str, Any],
        context: Dict[str, Any]
    ) -> ToolExecutionResult:
        """Dispatch execution to the specified tool."""
        tool = self.get(tool_name)
        if not tool:
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                output=None,
                error=f"Tool '{tool_name}' not found in registry."
            )

        try:
            return await tool.execute(params=params, context=context)
        except Exception as exc:
            logger.error("Tool execution failed", tool_name=tool_name, error=str(exc))
            return ToolExecutionResult(
                tool_name=tool_name,
                success=False,
                output=None,
                error=f"Execution error: {exc}"
            )
