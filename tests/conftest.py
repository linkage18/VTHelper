"""Shared fixtures for all tests."""
import sys
sys.path.insert(0, 'D:\\PythonProject\\LLM\\helper-vtuber\\src')

import pytest


@pytest.fixture
def tool_system():
    from vthelper.tools.system import create_tool_system
    return create_tool_system()


@pytest.fixture
def permission():
    from vthelper.agent.permission import PermissionMiddleware
    return PermissionMiddleware()


@pytest.fixture
def memory():
    from vthelper.agent.memory import MemoryStore
    import tempfile
    import os
    db = os.path.join(tempfile.gettempdir(), "vthelper_test.db")
    m = MemoryStore(db)
    yield m
    try:
        os.remove(db)
    except:
        pass


@pytest.fixture
def event_bus():
    from vthelper.infra.event_bus import EventBus
    EventBus._subscriptions = {}
    return EventBus


@pytest.fixture
def app():
    from vthelper.app import VTHelper
    return VTHelper()
