from typing import Dict, Any, List, Optional, Callable
from loguru import logger
from ..infra.event_bus import EventBus


class ToolDef:
    """Tool definition."""
    def __init__(self, name: str, description: str, parameters: dict,
                 execute: Callable[[Dict[str, Any]], Any]):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.execute = execute

    def to_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolNotFoundError(Exception):
    pass


class ToolSystem:
    """Central tool registry and executor."""

    def __init__(self):
        self._tools: Dict[str, ToolDef] = {}

    def register(self, tool: ToolDef):
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[ToolDef]:
        return self._tools.get(name)

    def list(self) -> List[str]:
        return list(self._tools.keys())

    def get_schemas(self) -> List[dict]:
        return [t.to_schema() for t in self._tools.values()]

    def get_openai_tools(self) -> List[dict]:
        """Backward-compatible alias for get_schemas()."""
        return self.get_schemas()

    async def execute(self, name: str, args: Dict[str, Any]) -> Any:
        tool = self._tools.get(name)
        if not tool:
            raise ToolNotFoundError(f"Tool '{name}' not found")
        try:
            result = tool.execute(args)
            if hasattr(result, '__await__'):
                result = await result
            return result
        except Exception as e:
            logger.error(f"Tool '{name}' failed: {e}")
            return {"error": str(e)}


# Alias for backward compatibility
ToolRegistry = ToolSystem


def create_tool_system() -> ToolSystem:
    """Create tool system and register all built-in tools."""
    ts = ToolSystem()
    from open_llm_vtuber.tools.opencode_tools import all_tools
    for t in all_tools:
        ts.register(t)
    logger.info(f"ToolSystem: {len(all_tools)} tools registered")
    return ts
