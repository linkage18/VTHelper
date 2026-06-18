from typing import Callable, Dict, Any, Optional


class ToolDef:
    """
    Tool definition. Matches MiMoCode/OpenCode Tool.Def pattern.

    Each tool has:
    - name: unique identifier
    - description: for LLM to understand when to use it
    - parameters: JSON Schema dict for function calling
    - execute: async callable that takes args dict
    """

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict,
        execute: Callable[[Dict[str, Any]], Any],
    ):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.execute = execute

    def to_openai_tool(self) -> dict:
        """Format as OpenAI function calling tool."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }
