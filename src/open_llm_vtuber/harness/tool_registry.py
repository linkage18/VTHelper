from typing import Dict, Any, List, Optional
from loguru import logger
from .tool import ToolDef
from .event_bus import EventBus


class ToolRegistry:
    """
    Central registry for all tools (built-in + MCP).
    Matches MiMoCode/OpenCode Tool.Registry.

    Manages:
    - Built-in tools (computer control, file ops, etc.)
    - MCP tools (from external MCP servers)
    - Formatting for OpenAI/Claude function calling
    """

    def __init__(self):
        self._tools: Dict[str, ToolDef] = {}

    def register(self, tool: ToolDef):
        """Register a built-in tool."""
        self._tools[tool.name] = tool
        logger.debug(f"Tool registered: {tool.name}")

    def register_mcp_tools(self, mcp_tools: List[dict]):
        """Register tools from MCP servers."""
        for t in mcp_tools:
            name = t.get("function", {}).get("name", t.get("name"))
            self._tools[name] = ToolDef(
                name=name,
                description=t.get("function", {}).get("description", ""),
                parameters=t.get("function", {}).get("parameters", {}),
                execute=None,
            )
        logger.debug(f"Registered {len(mcp_tools)} MCP tools")

    def get(self, name: str) -> Optional[ToolDef]:
        return self._tools.get(name)

    def get_openai_tools(self) -> List[dict]:
        """Get all tools in OpenAI function calling format."""
        return [t.to_openai_tool() for t in self._tools.values() if t.execute]

    def list_tools(self) -> List[str]:
        return list(self._tools.keys())

    async def execute(
        self,
        name: str,
        args: Dict[str, Any],
        permission_checker=None,
    ) -> Any:
        """Execute a tool by name, with optional permission check."""
        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Tool '{name}' not found")

        if not tool.execute:
            raise ValueError(f"Tool '{name}' has no execute function (MCP tools must use MCP executor)")

        # Permission check
        if permission_checker:
            allowed = await permission_checker(name, args)
            if not allowed:
                await EventBus.publish("tool.denied", {
                    "tool": name, "args": args,
                    "reason": "Permission denied by user"
                })
                return {"error": f"Tool '{name}' execution denied by user"}

        # Execute
        await EventBus.publish("tool.call", {"tool": name, "args": args})
        try:
            result = await tool.execute(args)
            await EventBus.publish("tool.result", {"tool": name, "result": result})
            return result
        except Exception as e:
            logger.error(f"Tool '{name}' execution failed: {e}")
            await EventBus.publish("tool.error", {"tool": name, "error": str(e)})
            return {"error": str(e)}
