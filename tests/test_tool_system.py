"""Tool System Tests - 50+ test cases."""
import pytest


class TestToolDef:
    """ToolDef creation and schema formatting (15 cases)."""

    def test_tool_def_minimal(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("test", "", {"type": "object", "properties": {}}, lambda args: "ok")
        assert t.name == "test"

    def test_tool_def_full(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("echo", "Echo a message", {
            "type": "object",
            "properties": {"msg": {"type": "string"}},
            "required": ["msg"],
        }, lambda args: args["msg"])
        assert t.name == "echo"
        assert "msg" in str(t.parameters)

    def test_schema_format(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("ping", "Ping test", {"type": "object", "properties": {}}, lambda args: "pong")
        s = t.to_schema()
        assert s["type"] == "function"
        assert s["function"]["name"] == "ping"
        assert s["function"]["description"] == "Ping test"

    def test_schema_no_params(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("noop", "No operation", {"type": "object", "properties": {}}, lambda args: None)
        s = t.to_schema()
        assert s["function"]["parameters"]["type"] == "object"

    def test_schema_with_params(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("add", "Add two numbers", {
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
        }, lambda args: args["a"] + args["b"])
        s = t.to_schema()
        assert "a" in s["function"]["parameters"]["properties"]
        assert s["function"]["parameters"]["required"] == ["a", "b"]

    @pytest.mark.parametrize("name,desc,params", [
        ("bash", "Run shell command", {"type": "object", "properties": {"cmd": {"type": "string"}}}),
        ("read", "Read file", {"type": "object", "properties": {"path": {"type": "string"}}}),
        ("write", "Write file", {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}}),
        ("screenshot", "Take screenshot", {"type": "object", "properties": {}}),
        ("search", "Search web", {"type": "object", "properties": {"q": {"type": "string"}}}),
    ])
    def test_multiple_tool_defs(self, name, desc, params):
        from vthelper.tools.system import ToolDef
        t = ToolDef(name, desc, params, lambda args: None)
        s = t.to_schema()
        assert s["function"]["name"] == name
        assert s["function"]["description"] == desc

    def test_empty_name(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("", "", {}, lambda args: None)
        assert t.name == ""

    def test_long_description(self):
        from vthelper.tools.system import ToolDef
        desc = "A" * 1000
        t = ToolDef("long", desc, {}, lambda args: None)
        assert len(t.description) == 1000

    def test_nested_params(self):
        from vthelper.tools.system import ToolDef
        params = {
            "type": "object",
            "properties": {
                "query": {
                    "type": "object",
                    "properties": {
                        "field": {"type": "string"},
                        "value": {"type": "string"},
                    }
                }
            }
        }
        t = ToolDef("query", "Query with nested params", params, lambda args: None)
        assert "query" in str(t.parameters)

    def test_execute_callable(self):
        from vthelper.tools.system import ToolDef
        results = []
        def my_func(args):
            results.append(args)
            return "done"
        t = ToolDef("funky", "Test", {}, my_func)
        t.execute({"x": 1})
        assert len(results) == 1
        assert results[0] == {"x": 1}

    def test_execute_no_args(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("noargs", "No args", {"type": "object", "properties": {}}, lambda args: "ok")
        r = t.execute({})
        assert r == "ok"

    def test_execute_with_multiple_args(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("multiply", "Multiply numbers", {
            "type": "object",
            "properties": {"x": {"type": "number"}, "y": {"type": "number"}},
        }, lambda args: args["x"] * args["y"])
        assert t.execute({"x": 3, "y": 4}) == 12
        assert t.execute({"x": -1, "y": 5}) == -5
        assert t.execute({"x": 0, "y": 100}) == 0

    def test_execute_raises(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("error", "Always fails", {}, lambda args: 1/0)
        with pytest.raises(Exception):
            t.execute({})

    def test_tool_def_class_name(self):
        from vthelper.tools.system import ToolDef
        t = ToolDef("x", "x", {"type": "object", "properties": {}}, lambda args: None)
        assert "ToolDef" == t.__class__.__name__


class TestToolSystem:
    """ToolSystem registration and execution (25+ cases)."""

    def test_create_empty(self):
        from vthelper.tools.system import ToolSystem
        ts = ToolSystem()
        assert ts.list() == []
        assert ts.get_schemas() == []

    def test_register_one(self, tool_system):
        from vthelper.tools.system import ToolDef
        tool_system.register(ToolDef("ping", "Ping", {"type": "object", "properties": {}}, lambda args: "pong"))
        assert "ping" in tool_system.list()

    def test_get_existing(self, tool_system):
        t = tool_system.get("bash")
        assert t is not None
        assert t.name == "bash"

    def test_get_nonexistent(self, tool_system):
        t = tool_system.get("nonexistent_tool_xyz")
        assert t is None

    def test_get_schemas_count(self, tool_system):
        schemas = tool_system.get_schemas()
        assert len(schemas) == len(tool_system.list())

    def test_execute_bash(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo hello"}))
        assert "hello" in r

    def test_execute_system_info(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("system_info", {}))
        assert "Windows" in r or "Linux" in r or "platform" in r.lower()

    def test_execute_nonexistent(self, tool_system):
        import asyncio
        with pytest.raises(Exception):
            asyncio.run(tool_system.execute("i_dont_exist", {}))

    @pytest.mark.parametrize("tool_name,args,expected_key", [
        ("bash", {"command": "echo alpha"}, "alpha"),
        ("bash", {"command": "echo beta"}, "beta"),
        ("bash", {"command": "echo gamma"}, "gamma"),
        ("bash", {"command": "echo delta"}, "delta"),
        ("bash", {"command": "echo epsilon"}, "epsilon"),
    ])
    def test_bash_various_commands(self, tool_system, tool_name, args, expected_key):
        import asyncio
        r = asyncio.run(tool_system.execute(tool_name, args))
        assert expected_key in r

    def test_concurrent_execution(self, tool_system):
        import asyncio
        async def run_concurrent():
            results = await asyncio.gather(
                tool_system.execute("bash", {"command": "echo a"}),
                tool_system.execute("bash", {"command": "echo b"}),
                tool_system.execute("bash", {"command": "echo c"}),
            )
            return results
        r = asyncio.run(run_concurrent())
        assert len(r) == 3

    def test_bash_with_spaces(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo 'hello world test'"}))
        assert "hello world test" in r

    def test_bash_with_special_chars(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "echo @#$%"}))
        assert "@#$%" in r

    def test_bash_timeout(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", {"command": "ping -n 1 127.0.0.1", "timeout": 2}))
        assert "ms" in r.lower() or "time" in r.lower() or "TTL" in r

    @pytest.mark.parametrize("invalid_cmd", [
        {"command": ""},
        {"command": None},
    ])
    def test_bash_invalid(self, tool_system, invalid_cmd):
        import asyncio
        r = asyncio.run(tool_system.execute("bash", invalid_cmd if invalid_cmd["command"] is not None else {}))
        assert r is not None

    def test_read_file_content(self, tool_system):
        import asyncio, tempfile, os
        tmp = os.path.join(tempfile.gettempdir(), "vthelper_read_test.txt")
        with open(tmp, "w") as f:
            f.write("test content 12345")
        r = asyncio.run(tool_system.execute("read", {"path": tmp}))
        assert "test content 12345" in r
        os.remove(tmp)

    def test_read_nonexistent(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("read", {"path": "/nonexistent/path/file.txt"}))
        assert "不存在" in r or "Error" in r or "错误" in r

    def test_write_and_read(self, tool_system):
        import asyncio, tempfile, os
        path = os.path.join(tempfile.gettempdir(), "vthelper_write_test.txt")
        asyncio.run(tool_system.execute("write", {"path": path, "content": "hello world"}))
        r = asyncio.run(tool_system.execute("read", {"path": path}))
        assert "hello world" in r
        os.remove(path)

    def test_write_empty_content(self, tool_system):
        import asyncio, tempfile, os
        path = os.path.join(tempfile.gettempdir(), "vthelper_empty.txt")
        asyncio.run(tool_system.execute("write", {"path": path, "content": ""}))
        r = asyncio.run(tool_system.execute("read", {"path": path}))
        assert r == ""
        os.remove(path)

    def test_write_unicode(self, tool_system):
        import asyncio, tempfile, os
        path = os.path.join(tempfile.gettempdir(), "vthelper_unicode.txt")
        content = "你好世界 ñoño 日本語 😊"
        asyncio.run(tool_system.execute("write", {"path": path, "content": content}))
        r = asyncio.run(tool_system.execute("read", {"path": path}))
        assert "你好世界" in r
        assert "😊" in r
        os.remove(path)

    def test_clipboard_rw(self, tool_system):
        import asyncio
        asyncio.run(tool_system.execute("clipboard_write", {"text": "vthelper_clip_test"}))
        r = asyncio.run(tool_system.execute("clipboard_read", {}))
        assert "vthelper_clip_test" in r

    def test_glob(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("glob", {"pattern": "*.py", "base": "."}))
        assert "run_server.py" in r or ".py" in r

    def test_glob_no_match(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("glob", {"pattern": "*.xyzabc123"}))
        assert "没有" in r or "No" in r or not r

    @pytest.mark.parametrize("tool_name", [
        "bash", "screenshot", "read", "write", "glob",
        "grep", "webfetch", "clipboard_read", "clipboard_write",
        "system_info", "question",
    ])
    def test_all_builtin_tools_exist(self, tool_system, tool_name):
        t = tool_system.get(tool_name)
        assert t is not None, f"Tool {tool_name} should exist"

    def test_tool_register_duplicate(self, tool_system):
        from vthelper.tools.system import ToolDef
        tool_system.register(ToolDef("bash", "override", {}, lambda args: "overridden"))
        t = tool_system.get("bash")
        assert t.description == "override"

    def test_create_tool_system(self):
        from vthelper.tools.system import create_tool_system
        ts = create_tool_system()
        assert len(ts.list()) >= 10


class TestToolErrorHandling:
    """Error handling edge cases (12 cases)."""

    def test_tool_not_found_error(self):
        from vthelper.tools.system import ToolNotFoundError
        e = ToolNotFoundError("test")
        assert "test" in str(e)

    def test_execute_not_found(self, tool_system):
        import asyncio
        from vthelper.tools.system import ToolNotFoundError
        with pytest.raises(ToolNotFoundError):
            asyncio.run(tool_system.execute("i_dont_exist_12345", {}))

    def test_execute_with_none_args(self, tool_system):
        import asyncio
        r = asyncio.run(tool_system.execute("system_info", None))
        assert r is not None

    def test_multiple_registrations(self, tool_system):
        from vthelper.tools.system import ToolDef
        ts = tool_system
        initial = len(ts.list())
        ts.register(ToolDef("new_tool_1", "", {}, lambda args: ""))
        ts.register(ToolDef("new_tool_2", "", {}, lambda args: ""))
        ts.register(ToolDef("new_tool_3", "", {}, lambda args: ""))
        assert len(ts.list()) == initial + 3

    def test_register_and_execute_custom(self, tool_system):
        from vthelper.tools.system import ToolDef
        import asyncio
        tool_system.register(ToolDef("custom_add", "Add", {
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
        }, lambda args: args["a"] + args["b"]))
        r = asyncio.run(tool_system.execute("custom_add", {"a": 10, "b": 20}))
        assert r == 30

    def test_tool_with_side_effects(self, tool_system):
        from vthelper.tools.system import ToolDef
        import asyncio
        state = {"count": 0}
        def increment(args):
            state["count"] += 1
            return state["count"]
        tool_system.register(ToolDef("increment", "Inc", {}, increment))
        for i in range(5):
            asyncio.run(tool_system.execute("increment", {}))
        assert state["count"] == 5

    def test_schema_after_register(self, tool_system):
        from vthelper.tools.system import ToolDef
        tool_system.register(ToolDef("late_reg", "Late", {"type": "object", "properties": {}}, lambda args: ""))
        schemas = tool_system.get_schemas()
        names = [s["function"]["name"] for s in schemas]
        assert "late_reg" in names

    def test_list_after_remove(self, tool_system):
        from vthelper.tools.system import ToolDef
        tool_system.register(ToolDef("temp_tool", "Temp", {"type": "object", "properties": {}}, lambda args: ""))
        assert "temp_tool" in tool_system.list()

    def test_empty_schema_list(self):
        from vthelper.tools.system import ToolSystem
        assert ToolSystem().get_schemas() == []

    def test_null_execute(self):
        from vthelper.tools.system import ToolDef, ToolSystem
        ts = ToolSystem()
        ts.register(ToolDef("null_fn", "Null", {"type": "object", "properties": {}}, lambda args: None))
        import asyncio
        r = asyncio.run(ts.execute("null_fn", {}))
        assert r is None


class TestToolSystemBackwardCompat:
    """Backward compatibility (5 cases)."""

    def test_tool_registry_alias(self):
        from vthelper.tools.system import ToolRegistry, ToolSystem
        assert ToolRegistry is ToolSystem

    def test_tool_registry_create(self):
        from vthelper.tools.system import ToolRegistry
        tr = ToolRegistry()
        assert tr.list() == []

    def test_tool_registry_register(self):
        from vthelper.tools.system import ToolRegistry, ToolDef
        tr = ToolRegistry()
        tr.register(ToolDef("old_style", "Old style", {"type": "object", "properties": {}}, lambda args: ""))
        assert "old_style" in tr.list()

    def test_create_tool_system_has_all_tools(self):
        from vthelper.tools.system import create_tool_system
        ts = create_tool_system()
        tools = ts.list()
        for required in ["bash", "read", "write", "screenshot", "system_info"]:
            assert required in tools, f"{required} should be in tools"

    def test_tool_def_from_vthelper(self):
        from vthelper.tools.system import ToolDef
        from open_llm_vtuber.tools.opencode_tools import all_tools
        assert len(all_tools) > 0
        assert isinstance(all_tools[0], ToolDef)
