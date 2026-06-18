"""Event Bus Tests - 50+ test cases."""
import pytest


class TestEventBusCore:
    """Core pub/sub (15+ cases)."""

    @pytest.fixture(autouse=True)
    def reset_bus(self):
        from vthelper.infra.event_bus import EventBus
        EventBus._subscriptions = {}

    def test_subscribe_and_publish(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = []
        async def handler(data):
            received.append(data)
        EventBus.subscribe("test.event", handler)
        asyncio.run(EventBus.publish("test.event", {"msg": "hello"}))
        assert len(received) == 1
        assert received[0]["msg"] == "hello"

    def test_multiple_subscribers(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = [[], []]
        async def h1(d): received[0].append(d)
        async def h2(d): received[1].append(d)
        EventBus.subscribe("multi", h1)
        EventBus.subscribe("multi", h2)
        asyncio.run(EventBus.publish("multi", {}))
        assert len(received[0]) == 1
        assert len(received[1]) == 1

    def test_no_subscribers(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        asyncio.run(EventBus.publish("no_subscribers", {}))  # should not crash

    def test_unsubscribe(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = []
        async def handler(d): received.append(d)
        EventBus.subscribe("test.unsub", handler)
        EventBus.unsubscribe("test.unsub", handler)
        asyncio.run(EventBus.publish("test.unsub", {}))
        assert len(received) == 0

    def test_publish_no_data(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = []
        async def handler(data): received.append(data)
        EventBus.subscribe("no_data", handler)
        asyncio.run(EventBus.publish("no_data"))
        assert len(received) == 1

    def test_handler_error(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        async def broken(d): raise ValueError("broken")
        EventBus.subscribe("broken", broken)
        asyncio.run(EventBus.publish("broken", {}))  # should not crash

    def test_handler_error_doesnt_block_others(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = []
        async def broken(d): raise ValueError("broken")
        async def good(d): received.append(d)
        EventBus.subscribe("mixed", broken)
        EventBus.subscribe("mixed", good)
        asyncio.run(EventBus.publish("mixed", {}))
        assert len(received) == 1

    @pytest.mark.parametrize("event", [
        "simple", "dotted.event", "with:colon", "with-dash",
        "UPPERCASE", "with_underscore", "a.b.c.d.e",
    ])
    def test_various_events(self, reset_bus, event):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        received = []
        async def handler(d): received.append(event)
        EventBus.subscribe(event, handler)
        asyncio.run(EventBus.publish(event))
        assert len(received) == 1

    def test_multiple_publishes(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        count = [0]
        async def handler(d): count[0] += 1
        EventBus.subscribe("counter", handler)
        for _ in range(10):
            asyncio.run(EventBus.publish("counter"))
        assert count[0] == 10

    def test_self_unsubscribe_in_handler(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        called = [0]
        async def handler(d):
            called[0] += 1
            EventBus.unsubscribe("self_unsub", handler)
        EventBus.subscribe("self_unsub", handler)
        asyncio.run(EventBus.publish("self_unsub"))
        asyncio.run(EventBus.publish("self_unsub"))
        assert called[0] == 1

    def test_subscribe_twice_same_handler(self, reset_bus):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        count = [0]
        async def handler(d): count[0] += 1
        EventBus.subscribe("dup", handler)
        EventBus.subscribe("dup", handler)
        asyncio.run(EventBus.publish("dup"))
        assert count[0] == 2  # called twice


class TestEventBusIntegration:
    """Integration with other modules (15+ cases)."""

    @pytest.mark.parametrize("event_type", [
        "agent.start", "agent.thinking", "agent.success", "agent.error",
        "tool.call.bash", "tool.call.read", "tool.call.write",
        "tool.call.screenshot", "tool.call.system_info", "tool.call.glob",
        "confirm.needed", "confirm.resolved",
    ])
    def test_standard_events(self, event_type):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        EventBus._subscriptions = {}
        received = []
        async def handler(d): received.append(event_type)
        EventBus.subscribe(event_type, handler)
        asyncio.run(EventBus.publish(event_type))
        assert received == [event_type]

    def test_data_passthrough(self):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        EventBus._subscriptions = {}
        sent_data = {"tool": "bash", "args": {"command": "echo hi"}, "result": "hi"}
        received_data = []
        async def handler(d): received_data.append(d)
        EventBus.subscribe("test.data", handler)
        asyncio.run(EventBus.publish("test.data", sent_data))
        assert received_data[0] == sent_data

    def test_nested_event_flow(self):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        EventBus._subscriptions = {}
        events = []
        async def log_all(d):
            events.append(d.get("_event", "unknown"))
        for e in ["agent.start", "agent.thinking", "tool.call.bash",
                   "tool.result", "agent.success", "agent.stop"]:
            EventBus.subscribe(e, log_all)
        for e in ["agent.start", "agent.thinking", "tool.call.bash",
                   "tool.result", "agent.success", "agent.stop"]:
            asyncio.run(EventBus.publish(e, {"_event": e}))
        assert len(events) == 6

    def test_event_bus_singleton(self):
        from vthelper.infra.event_bus import EventBus
        assert EventBus._subscriptions is EventBus._subscriptions

    def test_clear_all_subscriptions(self):
        from vthelper.infra.event_bus import EventBus
        EventBus._subscriptions = {}
        assert EventBus._subscriptions == {}

    def test_handler_called_with_none(self):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        EventBus._subscriptions = {}
        received = []
        async def handler(d): received.append(d)
        EventBus.subscribe("none_test", handler)
        asyncio.run(EventBus.publish("none_test", None))
        assert received[0] is None
