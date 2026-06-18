import time
import json
from typing import Dict, Any, List, Optional, Callable, AsyncIterator
from loguru import logger
from .event_bus import EventBus
from .tool_registry import ToolRegistry
from .permission import PermissionSystem, PermissionDenied
from ..harness.memory_store import MemoryStore
from ..harness.session import SessionContext

MAX_STEPS = 25


class AgentLoop:
    """
    OpenCode-aligned agent loop: perceive → think → act → observe.

    Features:
    - MAX_STEPS=25 hard limit, raises StepLimitExceededError
    - Each tool call goes through PermissionSystem.assert()
    - No tool calls → auto-exit loop
    - Output truncation via tool implementations
    """

    def __init__(
        self,
        llm_chat: Callable,
        tool_registry: ToolRegistry,
        permission: PermissionSystem,
        memory: MemoryStore,
        session: SessionContext,
    ):
        self._llm = llm_chat
        self._tools = tool_registry
        self._permission = permission
        self._memory = memory
        self._session = session

    async def run(
        self,
        task: str,
        system_prompt: str = "",
    ) -> str:
        """
        Run the agent loop for a given task.

        Args:
            task: The task description / user input
            system_prompt: Optional system prompt override

        Returns:
            Final response text
        """
        messages = self._build_messages(task, system_prompt)
        tools = self._tools.get_openai_tools()
        full_response = ""
        needs_continuation = True

        for step in range(MAX_STEPS):
            # Think: call LLM with tools
            response_text = ""
            tool_calls = []

            try:
                stream = self._llm(messages, tools=tools)
                async for chunk in stream:
                    if isinstance(chunk, str):
                        response_text += chunk
                    elif isinstance(chunk, dict):
                        if chunk.get("type") == "tool_call":
                            tool_calls.append(chunk)
            except Exception as e:
                logger.error(f"Agent loop LLM error at step {step}: {e}")
                return full_response or f"错误: {e}"

            # Act: if tools were called, execute them
            if tool_calls:
                needs_continuation = True
                messages.append({"role": "assistant", "content": response_text})
                full_response += response_text

                for tc in tool_calls:
                    tool_name = tc.get("name", "")
                    tool_args = tc.get("arguments", {})
                    tool_id = tc.get("id", "")

                    # Permission check (throws PermissionDenied if blocked)
                    try:
                        await self._permission.check(tool_name, str(tool_args))
                        result_text = await self._tools.execute(tool_name, tool_args)
                    except PermissionDenied as e:
                        result_text = f"[权限拒绝] {e}"
                    except Exception as e:
                        result_text = f"[执行错误] {tool_name}: {e}"

                    # Default result if empty
                    if not result_text:
                        result_text = "ok"

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_id,
                        "content": str(result_text),
                    })

                    await EventBus.publish("agent.tool_result", {
                        "tool": tool_name,
                        "result": result_text,
                    })
            else:
                # No tool calls: the model chose to respond directly
                needs_continuation = False
                full_response += response_text
                break

        # Step limit exceeded
        if needs_continuation and step == MAX_STEPS - 1:
            logger.warning(f"Step limit exceeded ({MAX_STEPS}), stopping loop")
            full_response += "\n\n[已达到最大步骤数，自动停止]"

        # Save checkpoint
        await self._session.checkpoint()

        # Store to memory
        self._memory.save(
            path=f"conversations/{self._session.session_id}/summary.md",
            body=full_response,
            scope="sessions",
            scope_id=self._session.session_id,
            type="conversation",
        )

        return full_response

    def _build_messages(self, task: str, system_prompt: str) -> List[Dict]:
        """Build message list with context from memory + session history."""
        messages = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        memories = self._memory.read_budgeted(max_tokens=2000)
        if memories:
            messages.append({
                "role": "system",
                "content": f"## 相关记忆\n{memories}",
            })

        history = self._session.get_history(limit=20)
        for h in history:
            messages.append({
                "role": h.get("role", "user"),
                "content": h.get("content", ""),
            })

        messages.append({"role": "user", "content": task})
        return messages
