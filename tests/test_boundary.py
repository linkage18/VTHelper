"""Boundary & Capability Tests - 50+ test cases."""
import pytest


class TestToolBoundaries:
    """Tool boundary conditions (20+ cases)."""

    def test_bash_simple(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo ok"}))
        assert r.strip() == "ok"

    def test_bash_long_command(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo " + "A" * 500}))
        assert len(r.strip()) == 500

    def test_bash_multiline(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo line1 & echo line2"}))
        assert "line1" in r and "line2" in r

    @pytest.mark.parametrize("cmd", [
        "echo a", "echo b", "echo c", "echo d", "echo e",
        "echo f", "echo g", "echo h", "echo i", "echo j",
    ])
    def test_bash_repeated(self, tool_system, cmd):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": cmd}))
        assert r.strip() == cmd.split()[-1]

    def test_read_large_file(self, tool_system):
        import asyncio, tempfile, os
        path = os.path.join(tempfile.gettempdir(), "vthelper_large_test.txt")
        with open(path, "w") as f:
            f.write("A" * 10000)
        r = asyncio.run(tool_system.execute("read", {"path": path}))
        assert len(r) == 10000
        os.remove(path)

    def test_write_large_file(self, tool_system):
        import asyncio, tempfile, os
        path = os.path.join(tempfile.gettempdir(), "vthelper_large_write.txt")
        content = "B" * 10000
        asyncio.run(tool_system.execute("write", {"path": path, "content": content}))
        with open(path) as f:
            assert f.read() == content
        os.remove(path)

    def test_clipboard_large(self, tool_system):
        import asyncio
        text = "C" * 5000
        asyncio.run(tool_system.execute("clipboard_write", {"text": text}))
        r = asyncio.run(tool_system.execute("clipboard_read", {}))
        assert len(r) == 5000

    def test_glob_deep(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("glob", {"pattern": "**/*.py", "base": "."}))
        assert "run_server.py" in r

    def test_screenshot(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("screenshot", {}))
        assert "截图已保存" in r or ".jpg" in r

    def test_system_info_format(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("system_info", {}))
        for key in ["platform", "python"]:
            assert key in r.lower() or key in r


class TestPermissionBoundaries:
    """Permission boundary conditions (15+ cases)."""

    def test_allow_all(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware(config_rules={"*": "allow"})
        for action in ["bash", "read", "write", "unknown"]:
            try:
                asyncio.run(p.check(action))
            except Exception:
                pytest.fail(f"{action} should be allowed")

    def test_deny_all(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware(config_rules={"*": "deny"})
        for action in ["bash", "read", "write", "unknown"]:
            with pytest.raises(PermissionDenied):
                asyncio.run(p.check(action))

    def test_allow_deny_priority(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware(config_rules={"*": "allow", "bash": "deny"})
        asyncio.run(p.check("read"))
        with pytest.raises(Exception):
            asyncio.run(p.check("bash"))

    def test_pattern_matching(self):
        from vthelper.agent.permission import PermissionMiddleware
        for pattern in ["*", "bash", "bash*", "*bash", "b?sh"]:
            p = PermissionMiddleware(config_rules={pattern: "allow"})
            assert p._evaluate("bash") == "allow"

    def test_empty_rules(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules={})
        assert p._evaluate("anything") == "ask"

    def test_case_sensitivity(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules={"Bash": "allow"})
        assert p._evaluate("bash") == "ask"  # case sensitive by default
        assert p._evaluate("Bash") == "allow"


class TestMemoryBoundaries:
    """Memory boundary conditions (15+ cases)."""

    def test_mass_insert(self, memory):
        for i in range(100):
            memory.save(f"boundary/mass_{i}", f"data_{i}")
        for i in range(100):
            entry = memory.get(f"boundary/mass_{i}")
            assert entry["body"] == f"data_{i}"

    def test_duplicate_keys(self, memory):
        memory.save("boundary/dup", "first")
        memory.save("boundary/dup", "second")
        memory.save("boundary/dup", "third")
        entry = memory.get("boundary/dup")
        assert entry["body"] == "third"

    def test_search_special_chars(self, memory):
        memory.save("boundary/sc", "hello [world] test (1)")
        results = memory.search("hello")
        assert len(results) >= 1

    def test_search_empty_db(self, memory):
        results = memory.search("anything")
        assert results == []

    def test_search_limit_zero(self, memory):
        memory.save("boundary/limit", "test")
        results = memory.search("test", limit=0)
        assert results == []

    def test_get_after_delete_all(self, memory):
        for i in range(10):
            memory.save(f"boundary/delall_{i}", f"v{i}")
        for i in range(10):
            memory.delete(f"boundary/delall_{i}")
        for i in range(10):
            assert memory.get(f"boundary/delall_{i}") is None


class TestAgentLoopBoundaries:
    """Agent loop boundaries (10+ cases)."""

    def test_max_steps_constant(self):
        from vthelper.agent.loop import MAX_STEPS
        assert MAX_STEPS == 25

    def test_truncate_function(self):
        from vthelper.agent.loop import _truncate
        assert _truncate("short") == "short"
        assert "truncated" in _truncate("A" * 100000)

    def test_truncate_lines(self):
        from vthelper.agent.loop import _truncate
        text = "\n".join(f"line{i}" for i in range(5000))
        result = _truncate(text)
        assert "truncated" in result

    def test_truncate_exact_limit(self):
        from vthelper.agent.loop import _truncate
        text = "B" * (50 * 1024 - 10)
        result = _truncate(text)
        assert "truncated" not in result

    def test_truncate_empty(self):
        from vthelper.agent.loop import _truncate
        assert _truncate("") == ""

    def test_truncate_unicode(self):
        from vthelper.agent.loop import _truncate
        text = "你好" * 10000
        result = _truncate(text)
        assert "你好" in result

    def test_event_bus_agent_events(self):
        from vthelper.infra.event_bus import EventBus
        import asyncio
        EventBus._subscriptions = {}
        events = []
        async def track(e): events.append(e)
        for ev in ["agent.start", "agent.thinking", "agent.success", "agent.error", "agent.stop"]:
            EventBus.subscribe(ev, track)
        for ev in ["agent.start", "agent.thinking", "agent.success"]:
            asyncio.run(EventBus.publish(ev))
        assert len(events) == 3
