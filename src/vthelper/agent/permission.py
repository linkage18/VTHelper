from typing import Dict, Any, Callable, Optional
import asyncio
import fnmatch
from loguru import logger


class PermissionDenied(Exception):
    pass


class PermissionMiddleware:
    """
    三级权限系统。
    规则: allow → 自动执行 | ask → 弹窗确认 | deny → 拒绝
    """

    def __init__(self, config_rules: Dict[str, str] = None,
                 event_bus=None, send_confirm: Callable = None):
        self._rules = config_rules or {}
        self._bus = event_bus
        self._send_confirm = send_confirm
        self._pending: Dict[str, asyncio.Future] = {}

    def set_send_confirm(self, handler: Callable):
        self._send_confirm = handler

    def set_event_bus(self, bus):
        self._bus = bus

    async def resolve(self, confirm_id: str, approved: bool, remember: bool = False):
        future = self._pending.get(confirm_id)
        if future and not future.done():
            future.set_result((approved, remember))

    async def check(self, action: str, resource: str = "") -> None:
        effect = self._evaluate(action)

        if effect == "allow":
            return
        if effect == "deny":
            raise PermissionDenied(f"工具 '{action}' 被策略禁止")

        # ask → 弹窗
        if not self._send_confirm:
            raise PermissionDenied(f"用户不在线")

        cid = f"{action}_{id(resource)}"
        fut = asyncio.get_event_loop().create_future()
        self._pending[cid] = fut

        if self._bus:
            await self._bus.publish("confirm.needed", {
                "confirm_id": cid, "tool": action, "args": resource,
            })

        try:
            approved, remember = await asyncio.wait_for(fut, timeout=60)
        except asyncio.TimeoutError:
            raise PermissionDenied(f"用户超时未确认")
        finally:
            self._pending.pop(cid, None)

        if not approved:
            raise PermissionDenied(f"用户拒绝了工具调用")

    def _evaluate(self, action: str) -> str:
        for pattern, effect in self._rules.items():
            if fnmatch.fnmatch(action, pattern):
                return effect
        return "ask"
