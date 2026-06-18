import asyncio
from typing import Dict, Any, Set, Callable, Optional, List
from loguru import logger
from .event_bus import EventBus
from ..harness.memory_store import MemoryStore


class PermissionDenied(Exception):
    """Raised when a tool call is denied by permission system."""
    pass


class PermissionSystem:
    """
    OpenCode-aligned permission system.

    Each tool call goes through assert() which evaluates:
    1. Config-defined rules (from conf.yaml harness.permission)
    2. User-saved "always allow" rules (from SQLite)
    3. Default: {action: "*", effect: "ask"}

    Effects: "allow" → automatic | "ask" → user confirms | "deny" → blocked
    """

    def __init__(self, memory: MemoryStore = None,
                 config_rules: Dict[str, str] = None,
                 send_confirm: Callable = None):
        self._memory = memory
        # Config rules: {tool_name: "allow"|"ask"|"deny"}
        self._config_rules = config_rules or {}
        self._send_confirm = send_confirm
        self._pending_confirms: Dict[str, asyncio.Future] = {}

    def set_send_confirm(self, send_confirm: Callable):
        self._send_confirm = send_confirm

    async def resolve_confirm(self, confirm_id: str, approved: bool,
                              remember: bool = False):
        """Called when frontend responds to a confirm dialog."""
        future = self._pending_confirms.get(confirm_id)
        if future and not future.done():
            future.set_result((approved, remember))

    async def check(self, action: str, resource: str = "",
                     session_id: str = "") -> None:
        """
        Check if a tool call is allowed.
        Raises PermissionDenied if blocked.
        """
        effect = self._evaluate_config(action)

        if effect == "allow":
            return

        if effect == "deny":
            logger.warning(f"Permission denied: {action} ({resource})")
            raise PermissionDenied(f"工具 '{action}' 被策略禁止")

        if effect == "ask" and self._memory:
            saved = self._memory.search(
                f"permission_{action}", scope="permissions", limit=1,
            )
            if saved:
                logger.info(f"Permission auto-allowed (saved): {action}")
                return

        if not self._send_confirm:
            logger.warning(f"No confirm handler for '{action}' (id={id(self)}, config_rules: {self._config_rules}, memory={self._memory is not None})")
            raise PermissionDenied(f"用户不在线，拒绝工具调用: {action}")

        # Use the confirm handler to send WS message and wait for user response
        approved, remember = await self._send_confirm(action, resource)

        if not approved:
            raise PermissionDenied(f"用户拒绝了工具调用: {action}")

        if remember and self._memory:
            self._memory.save(
                path=f"permissions/{action}_{resource}.txt",
                body=f"permission_{action}",
                scope="permissions",
                scope_id=action,
                type="permission",
            )

    def _evaluate_config(self, action: str) -> str:
        """Evaluate config rules for a tool action."""
        # Exact match first
        if action in self._config_rules:
            return self._config_rules[action]

        # Wildcard match
        import fnmatch
        for pattern, effect in self._config_rules.items():
            if fnmatch.fnmatch(action, pattern):
                return effect

        # Default: ask
        return "ask"

    def get_default_config(self) -> Dict[str, str]:
        """Return default permission configuration."""
        return {
            "system_info": "allow",
            "glob": "allow",
            "grep": "allow",
            "question": "allow",
            "read": "ask",
            "bash": "ask",
            "screenshot": "ask",
            "webfetch": "ask",
            "clipboard_read": "ask",
            "clipboard_write": "ask",
            "write": "deny",
        }
