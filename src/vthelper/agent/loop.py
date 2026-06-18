from typing import Dict, Any, List, Optional, Callable
from loguru import logger
from ..infra.event_bus import EventBus


MAX_STEPS = 25
MAX_OUTPUT_BYTES = 50 * 1024
MAX_OUTPUT_LINES = 2000


def _truncate(text: str) -> str:
    if len(text) > MAX_OUTPUT_BYTES:
        text = text[:MAX_OUTPUT_BYTES] + "\n... (output truncated)"
    lines = text.split("\n")
    if len(lines) > MAX_OUTPUT_LINES:
        text = "\n".join(lines[:MAX_OUTPUT_LINES]) + "\n... (output truncated)"
    return text


class AgentLoop:
    """
    Perceive → Think → Act → Observe 主循环。
    每次调用 run() 都是独立执行，记忆通过 MemorySystem.recall() 重建。
    """

    def __init__(self, tools, permission, memory, config: dict):
        self._tools = tools
        self._permission = permission
        self._memory = memory  # MemorySystem instance
        self._config = config
        self._llm = None

    def set_llm(self, llm: Callable):
        self._llm = llm

    async def run(self, task: str, images: List[str] = None) -> str:
        if not self._llm:
            raise RuntimeError("LLM not set")

        await EventBus.publish("agent.start", {})

        # Perceive: 从记忆系统重建上下文 (独立快照)
        recalled = await self._memory.recall(task)

        messages = []
        if recalled.episodic:
            ctx = "\n".join(f"- {e.content[:200]}" for e in recalled.episodic)
            messages.append({"role": "system", "content": f"## 相关历史\n{ctx}"})
        if recalled.semantic:
            ctx = "\n".join(f"- {e.key}: {e.content[:200]}" for e in recalled.semantic)
            messages.append({"role": "system", "content": f"## 已知信息\n{ctx}"})

        messages.append({"role": "user", "content": task})
        tools_schema = self._tools.get_schemas()
        full_response = ""

        for step in range(MAX_STEPS):
            await EventBus.publish("agent.thinking", {"step": step})

            response_text = ""
            tool_calls = []

            try:
                stream = self._llm(messages, tools=tools_schema)
                async for chunk in stream:
                    if isinstance(chunk, str):
                        response_text += chunk
                    elif isinstance(chunk, dict) and chunk.get("type") == "tool_call":
                        tool_calls.append(chunk)
            except Exception as e:
                logger.error(f"AgentLoop LLM error: {e}")
                return full_response or f"错误: {e}"

            if not tool_calls:
                full_response += response_text
                await EventBus.publish("agent.success", {"response": full_response})
                break

            messages.append({"role": "assistant", "content": response_text})
            full_response += response_text

            for tc in tool_calls:
                name = tc.get("name", "")
                args = tc.get("arguments", {})
                tool_id = tc.get("id", "")

                try:
                    await self._permission.check(name, str(args))
                    result = await self._tools.execute(name, args)
                except Exception as e:
                    result = f"[拒绝/错误] {e}"

                result = _truncate(str(result) if result else "ok")
                messages.append({
                    "role": "tool", "tool_call_id": tool_id, "content": result,
                })
                await EventBus.publish(f"tool.call.{name}", {"args": args, "result": result})

        else:
            await EventBus.publish("agent.error", {"reason": f"达到最大步数 {MAX_STEPS}"})
            full_response += f"\n\n[已达到最大步骤数 {MAX_STEPS}，自动停止]"

        # Observe: 存储会话到情景记忆
        await self._memory.store_session(
            f"session_{int(time.time())}",
            [{"role": "human", "content": task}, {"role": "ai", "content": full_response}],
        )

        return full_response
