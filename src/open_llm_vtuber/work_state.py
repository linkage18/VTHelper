import json
from typing import Callable, Coroutine, Optional
from loguru import logger


class WorkStateManager:
    """
    Manages the AI assistant's work state and pushes state changes to the frontend
    via WebSocket. This is independent of the audio streaming pipeline.
    """

    VALID_STATES = {"idle", "thinking", "working", "success", "error"}

    def __init__(self, send_text: Callable[[str], Coroutine]):
        self._send_text = send_text
        self._state = "idle"

    @property
    def state(self) -> str:
        return self._state

    async def set_state(
        self,
        state: str,
        *,
        expression: Optional[str] = None,
        bubble_text: Optional[str] = None,
    ):
        if state not in self.VALID_STATES:
            logger.warning(f"Invalid state: {state}, ignoring")
            return

        self._state = state
        payload = {"type": "state", "state": state}
        if expression is not None:
            payload["expression"] = expression
        if bubble_text is not None:
            payload["bubble_text"] = bubble_text
        await self._send_text(json.dumps(payload))
        logger.debug(f"WorkState: {state} (expr={expression}, bubble={bubble_text})")

    async def on_thinking(self):
        await self.set_state("thinking", bubble_text="嗯...")

    async def on_working(self, msg="工作中..."):
        await self.set_state("working", bubble_text=msg)

    async def on_idle(self):
        await self.set_state("idle")

    async def on_success(self, msg="完成啦！"):
        await self.set_state("success", expression="joy", bubble_text=msg)

    async def on_error(self, msg="出错了..."):
        await self.set_state("error", expression="sadness", bubble_text=msg)
