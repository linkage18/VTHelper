from typing import Callable, Dict, Any, List
from loguru import logger


class EventBus:
    """
    Simple event bus for decoupled component communication.
    Replaces Effect-TS DI pattern from MiMoCode.
    """

    _subscriptions: Dict[str, List[Callable]] = {}

    @classmethod
    def subscribe(cls, event_type: str, handler: Callable):
        if event_type not in cls._subscriptions:
            cls._subscriptions[event_type] = []
        cls._subscriptions[event_type].append(handler)

    @classmethod
    def unsubscribe(cls, event_type: str, handler: Callable):
        if event_type in cls._subscriptions:
            cls._subscriptions[event_type] = [
                h for h in cls._subscriptions[event_type] if h != handler
            ]

    @classmethod
    async def publish(cls, event_type: str, data: Dict[str, Any] = None):
        if event_type not in cls._subscriptions:
            return
        for handler in cls._subscriptions[event_type]:
            try:
                if data:
                    await handler(data)
                else:
                    await handler()
            except Exception as e:
                logger.error(f"EventBus handler error for {event_type}: {e}")
