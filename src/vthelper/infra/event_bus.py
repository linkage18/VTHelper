from typing import Callable, Dict, Any, List
from loguru import logger


class EventBus:
    """Application-wide event bus for decoupled communication."""

    _subscriptions: Dict[str, List[Callable]] = {}

    @classmethod
    def subscribe(cls, event: str, handler: Callable):
        if event not in cls._subscriptions:
            cls._subscriptions[event] = []
        cls._subscriptions[event].append(handler)

    @classmethod
    def unsubscribe(cls, event: str, handler: Callable):
        if event in cls._subscriptions:
            cls._subscriptions[event] = [
                h for h in cls._subscriptions[event] if h != handler
            ]

    @classmethod
    async def publish(cls, event: str, data: Dict[str, Any] = None):
        if event not in cls._subscriptions:
            return
        for handler in cls._subscriptions[event]:
            try:
                await handler(data or {})
            except Exception as e:
                logger.error(f"EventBus: handler error for '{event}': {e}")
