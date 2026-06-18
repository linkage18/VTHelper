"""VTHelper Application - 统一入口/启动/停止/API"""

import asyncio
from typing import Any, Callable, Optional
from loguru import logger

from .infra.event_bus import EventBus
from .infra.config import AppConfig
from .engine.manager import EngineManager


class VTHelper:
    """
    VTHelper Application - 统一入口。

    用法:
        app = VTHelper("conf.yaml")
        await app.start()
        reply = await app.chat("你好")
        await app.stop()
    """

    def __init__(self, config_path: str = "conf.yaml"):
        self.config = AppConfig(config_path)
        self.bus = EventBus()
        self._started = False

        # L3: Engines
        self.engine: Optional[EngineManager] = None

        # L4: Agent (lazy init in start)
        self.tools = None
        self.agent = None
        self.permission = None
        self.memory = None

        # L2: Transport
        self.transport = None

    async def start(self):
        """Start all components."""
        cfg = self.config.load()

        # L3: Start engines
        self.engine = EngineManager(cfg)
        await self.engine.start()

        # L5: Register tools
        from .tools.system import create_tool_system
        self.tools = create_tool_system()

        # L4: Permission
        from .agent.permission import PermissionMiddleware
        self.permission = PermissionMiddleware(
            config_rules=self.config.get_harness_permission(),
            event_bus=self.bus,
        )

        # L4: Memory System (分层记忆)
        from .agent.memory import MemorySystem
        self.memory = MemorySystem()

        # L4: Agent loop
        from .agent.loop import AgentLoop
        self.agent = AgentLoop(
            tools=self.tools,
            permission=self.permission,
            memory=self.memory,
            config=cfg,
        )

        self._started = True
        logger.info("VTHelper started")

    async def stop(self):
        """Gracefully stop all components."""
        if self.transport:
            await self.transport.stop()
        if self.engine:
            await self.engine.stop()
        self._started = False
        logger.info("VTHelper stopped")

    # ──── Public API ────

    async def chat(self, text: str, images: list[str] = None) -> str:
        """Direct conversation. Returns AI reply."""
        if not self._started:
            raise RuntimeError("VTHelper not started")
        return await self.agent.run(text, images)

    async def execute_tool(self, name: str, args: dict = None) -> Any:
        """Execute a tool directly (bypasses permission)."""
        if not self._started:
            raise RuntimeError("VTHelper not started")
        return await self.tools.execute(name, args or {})

    def on(self, event: str, handler: Callable):
        """Subscribe to an event."""
        self.bus.subscribe(event, handler)

    def off(self, event: str, handler: Callable):
        """Unsubscribe from an event."""
        self.bus.unsubscribe(event, handler)

    @property
    def status(self) -> dict:
        """Get system status."""
        return {
            "running": self._started,
            "engines": {
                "asr": self.engine.asr is not None if self.engine else False,
                "tts": self.engine.tts is not None if self.engine else False,
                "live2d": self.engine.live2d is not None if self.engine else False,
            },
            "tools": len(self.tools.list()) if self.tools else 0,
        }
