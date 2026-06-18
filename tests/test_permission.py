"""Permission System Tests - 50+ test cases."""
import pytest


class TestPermissionRules:
    """Permission rule evaluation (20+ cases)."""

    @pytest.mark.parametrize("rules,action,expected", [
        ({"bash": "allow"}, "bash", "allow"),
        ({"bash": "deny"}, "bash", "deny"),
        ({"bash": "ask"}, "bash", "ask"),
        ({"*": "allow", "write": "deny"}, "read", "allow"),
        ({"*": "allow", "write": "deny"}, "write", "deny"),
        ({"read": "allow"}, "bash", "ask"),
        ({}, "anything", "ask"),
        ({"clipboard_*": "allow"}, "clipboard_read", "allow"),
        ({"clipboard_*": "allow"}, "clipboard_write", "allow"),
        ({"bash": "deny", "read": "allow", "write": "ask"}, "bash", "deny"),
        ({"bash": "deny", "read": "allow", "write": "ask"}, "read", "allow"),
        ({"bash": "deny", "read": "allow", "write": "ask"}, "write", "ask"),
        ({"bash": "deny", "read": "allow", "write": "ask"}, "screenshot", "ask"),
        ({"system_*": "allow"}, "system_info", "allow"),
        ({"*": "deny"}, "anything", "deny"),
        ({"*": "deny"}, "", "deny"),
        ({"": "allow"}, "something", "ask"),
        ({"file_read": "allow", "file_write": "deny"}, "file_read", "allow"),
        ({"file_read": "allow", "file_write": "deny"}, "file_write", "deny"),
        ({"file_read": "allow"}, "file_write", "ask"),
    ])
    def test_evaluate(self, rules, action, expected):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules=rules)
        assert p._evaluate(action) == expected

    def test_wildcard_all(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules={"*": "allow"})
        for action in ["bash", "read", "write", "screenshot", "system_info",
                        "glob", "grep", "webfetch", "question", "unknown"]:
            assert p._evaluate(action) == "allow"

    def test_wildcard_none(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware()
        for action in ["bash", "read"]:
            assert p._evaluate(action) == "ask"

    @pytest.mark.parametrize("rules", [
        {"bash": "allow"},
        {"bash": "deny"},
        {"bash": "ask"},
        {},
    ])
    def test_all_rules_covered(self, rules):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules=rules)
        assert p._evaluate("other") in ("allow", "deny", "ask")


class TestPermissionCheck:
    """Permission check flow (15+ cases)."""

    @pytest.mark.parametrize("action", [
        "bash", "read", "write", "screenshot", "system_info",
        "glob", "grep", "webfetch", "clipboard_read", "question",
    ])
    def test_allow_actions(self, action):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware(config_rules={action: "allow"})
        try:
            asyncio.run(p.check(action))
            assert True
        except Exception:
            pytest.fail(f"allow rule for {action} should not raise")

    def test_deny_raises(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware(config_rules={"bash": "deny"})
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check("bash"))

    def test_default_ask_no_handler(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware()
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check("bash"))

    def test_ask_with_handler_approve(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware()
        received = []
        async def confirm_handler(action, resource):
            received.append(action)
            return True, False
        p.set_send_confirm(confirm_handler)
        asyncio.run(p.check("bash"))
        assert "bash" in received

    def test_ask_with_handler_reject(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware()
        async def reject(action, resource):
            return False, False
        p.set_send_confirm(reject)
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check("bash"))

    def test_resolve_confirm(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware()
        async def confirm(action, resource):
            cid = f"{action}_{resource}"
            await asyncio.sleep(0.05)
            await p.resolve(cid, True, True)
            return True, True
        p.set_send_confirm(confirm)
        try:
            asyncio.run(p.check("bash"))
        except Exception:
            pytest.fail("Should pass")

    def test_timeout(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware()
        async def slow_handler(action, resource):
            await asyncio.sleep(5)
            return True, False
        p.set_send_confirm(slow_handler)
        with pytest.raises(PermissionDenied):
            asyncio.run(asyncio.wait_for(p.check("bash"), timeout=1))

    def test_remember(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware()
        remembered = []
        async def confirm(action, resource):
            remembered.append(action)
            return True, True
        p.set_send_confirm(confirm)
        asyncio.run(p.check("bash"))
        assert len(remembered) == 1


class TestPermissionIntegration:
    """Integration with tool system (15+ cases)."""

    def test_allow_tool_execution(self, tool_system):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware(config_rules={"system_info": "allow"})
        async def execute():
            await p.check("system_info")
            return await tool_system.execute("system_info", {})
        r = asyncio.run(execute())
        assert "Windows" in r or "platform" in r.lower()

    def test_deny_tool_blocked(self, tool_system):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware(config_rules={"bash": "deny"})
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check("bash"))

    def test_permission_denied_error_type(self):
        from vthelper.agent.permission import PermissionDenied
        e = PermissionDenied("test error")
        assert "test error" in str(e)
        assert isinstance(e, Exception)

    def test_send_confirm_setter(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware()
        async def h(a, r): return True, False
        p.set_send_confirm(h)
        assert p._send_confirm is h

    def test_config_rules_empty_dict(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules={})
        assert p._rules == {}

    def test_config_rules_none(self):
        from vthelper.agent.permission import PermissionMiddleware
        p = PermissionMiddleware(config_rules=None)
        assert p._rules == {}

    def test_check_unregistered_tool(self):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware()
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check("totally_unknown_tool_123"))

    @pytest.mark.parametrize("action", [
        "bash", "read", "write", "screenshot", "system_info",
        "glob", "grep", "webfetch", "clipboard_read", "clipboard_write",
        "question",
    ])
    def test_all_tools_deny_by_default(self, action):
        from vthelper.agent.permission import PermissionMiddleware, PermissionDenied
        import asyncio
        p = PermissionMiddleware()
        with pytest.raises(PermissionDenied):
            asyncio.run(p.check(action))

    def test_allow_all_then_deny_one(self):
        from vthelper.agent.permission import PermissionMiddleware
        import asyncio
        p = PermissionMiddleware(config_rules={"*": "allow", "bash": "deny"})
        for action in ["read", "write", "screenshot"]:
            try:
                asyncio.run(p.check(action))
            except Exception:
                pytest.fail(f"allow * should cover {action}")
        with pytest.raises(Exception):
            asyncio.run(p.check("bash"))
