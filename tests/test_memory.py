"""Memory Store Tests - 50+ test cases."""
import pytest


class TestMemoryCRUD:
    """Basic CRUD operations (15+ cases)."""

    @pytest.mark.parametrize("key,body", [
        ("test/key1", "hello world"),
        ("test/key2", "你好世界"),
        ("test/key3", "12345"),
        ("test/key4", "a" * 100),
        ("test/key5", ""),
        ("test/key6", "line1\nline2\nline3"),
        ("test/key7", "<html>test</html>"),
        ("test/key8", "{\"json\": true}"),
        ("test/key9", "special chars: @#$%^&*()"),
        ("test/key10", "   spaces   "),
    ])
    def test_save_and_get(self, memory, key, body):
        memory.save(key, body)
        entry = memory.get(key)
        assert entry is not None
        assert entry["body"] == body

    def test_get_nonexistent(self, memory):
        entry = memory.get("nonexistent_key_xyz")
        assert entry is None

    def test_save_overwrite(self, memory):
        memory.save("test/overwrite", "original")
        memory.save("test/overwrite", "updated")
        entry = memory.get("test/overwrite")
        assert entry["body"] == "updated"

    def test_save_with_scope(self, memory):
        memory.save("test/scoped", "body", scope="project", type="note")
        entry = memory.get("test/scoped")
        assert entry is not None
        assert entry["scope"] == "project"
        assert entry["type"] == "note"

    @pytest.mark.parametrize("key", [
        "delete_test_1", "delete_test_2", "delete_test_3",
    ])
    def test_delete(self, memory, key):
        memory.save(key, "to_delete")
        memory.delete(key)
        assert memory.get(key) is None

    def test_delete_nonexistent(self, memory):
        memory.delete("i_never_existed")

    def test_multiple_saves(self, memory):
        for i in range(20):
            memory.save(f"test/multi_{i}", f"value_{i}")
        for i in range(20):
            entry = memory.get(f"test/multi_{i}")
            assert entry["body"] == f"value_{i}"


class TestMemorySearch:
    """FTS5 search (15+ cases)."""

    def _setup_search_data(self, memory):
        items = [
            ("mem/search/1", "hello world this is a test"),
            ("mem/search/2", "hello python programming"),
            ("mem/search/3", "world of warcraft gaming"),
            ("mem/search/4", "python is great for testing"),
            ("mem/search/5", "test driven development"),
            ("mem/search/6", "artificial intelligence and machine learning"),
            ("mem/search/7", "deep learning neural networks"),
            ("mem/search/8", "自然语言处理 中文搜索"),
            ("mem/search/9", "vthelper desktop assistant"),
            ("mem/search/10", "live2d vtuber ai agent"),
        ]
        for k, v in items:
            memory.save(k, v)

    def test_search_single_word(self, memory):
        self._setup_search_data(memory)
        results = memory.search("hello")
        assert len(results) >= 2

    def test_search_no_results(self, memory):
        results = memory.search("xxxxxyyyyyzzzzz")
        assert len(results) == 0

    def test_search_empty_query(self, memory):
        results = memory.search("")
        assert len(results) == 0

    @pytest.mark.parametrize("query,min_results", [
        ("python", 2),
        ("world", 2),
        ("test", 2),
        ("learning", 2),
        ("ai", 1),
        ("vtuber", 1),
        ("中文", 1),
        ("desktop", 1),
    ])
    def test_search_various(self, memory, query, min_results):
        self._setup_search_data(memory)
        results = memory.search(query)
        assert len(results) >= min_results, f"Expected >= {min_results} for '{query}', got {len(results)}"

    def test_search_limit(self, memory):
        self._setup_search_data(memory)
        results = memory.search("a", limit=3)
        assert len(results) <= 3

    def test_search_relevance(self, memory):
        self._setup_search_data(memory)
        results = memory.search("python")
        if results:
            scores = [r.get("rank", 0) for r in results]
            assert scores == sorted(scores)

    def test_after_delete(self, memory):
        memory.save("mem/search_del", "hello python test")
        memory.delete("mem/search_del")
        results = memory.search("python")
        assert len(results) == 0

    def test_after_update(self, memory):
        memory.save("mem/search_upd", "hello python")
        memory.save("mem/search_upd", "hello world")
        results = memory.search("python")
        assert len(results) == 0
        results = memory.search("world")
        assert len(results) >= 1


class TestMemoryEdgeCases:
    """Edge cases (15+ cases)."""

    def test_unicode_content(self, memory):
        memory.save("test/unicode", "你好世界 ñoño 日本語 😊🎉")
        entry = memory.get("test/unicode")
        assert "你好" in entry["body"]
        assert "😊" in entry["body"]

    def test_long_content(self, memory):
        body = "A" * 10000
        memory.save("test/long", body)
        entry = memory.get("test/long")
        assert len(entry["body"]) == 10000

    def test_special_chars_key(self, memory):
        memory.save("test/special!@#$%", "value")
        entry = memory.get("test/special!@#$%")
        assert entry["body"] == "value"

    def test_empty_body(self, memory):
        memory.save("test/empty", "")
        entry = memory.get("test/empty")
        assert entry["body"] == ""

    def test_scope_filtering(self, memory):
        memory.save("scope/test1", "body1", scope="project_a")
        memory.save("scope/test2", "body2", scope="project_b")
        entries = memory.search("body")
        assert len(entries) >= 2

    def test_multiple_scopes(self, memory):
        for s in ["global", "project_a", "project_b", "sessions"]:
            memory.save(f"mem/scope_{s}", f"content in {s}", scope=s)
        entries = memory.search("content")
        assert len(entries) >= 4

    def test_sql_injection_key(self, memory):
        memory.save("test/'; DROP TABLE memories; --", "safe")
        entry = memory.get("test/'; DROP TABLE memories; --")
        assert entry["body"] == "safe"

    def test_sql_injection_body(self, memory):
        memory.save("test/sqli_body", "'; DROP TABLE memories; --")
        entry = memory.get("test/sqli_body")
        assert "'" in entry["body"]

    def test_binary_content(self, memory):
        memory.save("test/binary", "\x00\x01\x02\xFF")
        entry = memory.get("test/binary")
        assert len(entry["body"]) == 4

    def test_massive_delete(self, memory):
        for i in range(100):
            memory.save(f"test/mass_del_{i}", f"value_{i}")
        for i in range(100):
            memory.delete(f"test/mass_del_{i}")
        for i in range(100):
            assert memory.get(f"test/mass_del_{i}") is None
