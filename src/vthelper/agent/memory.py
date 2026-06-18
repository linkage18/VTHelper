"""
Hierarchical Memory System

三层记忆: Episodic(情景) + Semantic(语义) + Procedural(程序)
核心原则: 每次读取都是独立快照重建
"""

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from loguru import logger

# ─── Constants ───

TOKEN_BUDGET_EPISODIC = 2000
TOKEN_BUDGET_SEMANTIC = 3000
TOKEN_BUDGET_PROCEDURAL = 2000
TOKEN_BUDGET_TOTAL = 7000
EPISODIC_TTL = 86400  # 24h


def _estimate_tokens(text: str) -> int:
    return len(text) // 4


def _truncate_to_budget(entries: list, budget: int) -> list:
    tokens = 0
    result = []
    for e in entries:
        et = _estimate_tokens(e.content)
        if tokens + et > budget:
            break
        result.append(e)
        tokens += et
    return result


# ─── Data Models ───

@dataclass
class MemoryEntry:
    key: str
    tier: str  # "episodic" | "semantic" | "procedural"
    scope: str
    content: str
    importance: int = 5
    ttl: int = 0  # 0 = never expires
    created_at: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass
class RecallResult:
    episodic: list[MemoryEntry] = field(default_factory=list)
    semantic: list[MemoryEntry] = field(default_factory=list)
    procedural: list[MemoryEntry] = field(default_factory=list)
    total_tokens: int = 0


# ─── SQLite Base ───

class _BaseStore:
    def __init__(self, conn: sqlite3.Connection, tier: str):
        self._conn = conn
        self._tier = tier
        self._init_db()

    def _init_db(self):
        conn = self._conn
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS mem_{self._tier} (
                key TEXT PRIMARY KEY,
                scope TEXT NOT NULL DEFAULT 'global',
                content TEXT NOT NULL,
                importance INTEGER NOT NULL DEFAULT 5,
                ttl INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL DEFAULT 0,
                tags TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{self._tier}_scope ON mem_{self._tier}(scope)")
        conn.execute(f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS mem_{self._tier}_fts
            USING fts5(content, key)
        """)

    def _save(self, key: str, content: str, scope: str = "global",
              importance: int = 5, ttl: int = 0, tags: str = ""):
        now = int(time.time())
        conn = self._conn
        conn.execute(f"""
            INSERT INTO mem_{self._tier} (key, scope, content, importance, ttl, created_at, tags)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                content=excluded.content, importance=excluded.importance,
                ttl=excluded.ttl, tags=excluded.tags
        """, (key, scope, content, importance, ttl, now, tags))
        conn.execute(f"DELETE FROM mem_{self._tier}_fts WHERE key = ?", (key,))
        conn.execute(f"INSERT INTO mem_{self._tier}_fts (rowid, content, key) VALUES (?, ?, ?)",
                     (conn.execute(f"SELECT rowid FROM mem_{self._tier} WHERE key = ?", (key,)).fetchone()[0],
                      content, key))

    def _search(self, query: str, token_budget: int,
                scope: str = None) -> list[MemoryEntry]:
        conn = self._conn
        conn.row_factory = sqlite3.Row
        terms = [t for t in query.split() if len(t) > 1]
        if not terms:
            # No terms: just return recent by importance
            sql = f"SELECT * FROM mem_{self._tier}"
            params = []
            if scope:
                sql += " WHERE scope = ?"
                params.append(scope)
            sql += " ORDER BY importance DESC LIMIT 20"
        else:
            # LIKE search for each term
            conditions = " OR ".join("content LIKE ?" for _ in terms)
            sql = f"SELECT * FROM mem_{self._tier} WHERE ({conditions})"
            params = [f"%{t}%" for t in terms]
            if scope:
                sql += " AND scope = ?"
                params.append(scope)
            sql += " ORDER BY importance DESC, created_at DESC LIMIT 50"
        rows = conn.execute(sql, params).fetchall()
        entries = [
            MemoryEntry(
                key=r["key"], tier=self._tier, scope=r["scope"],
                content=r["content"], importance=r["importance"],
                ttl=r["ttl"], created_at=r["created_at"],
                tags=r["tags"].split(",") if r["tags"] else [],
            ) for r in rows
        ]
        return _truncate_to_budget(entries, token_budget)

    def _get(self, key: str) -> Optional[MemoryEntry]:
        conn = self._conn
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            f"SELECT * FROM mem_{self._tier} WHERE key = ?", (key,)
        ).fetchone()
        if row:
            return MemoryEntry(
                key=row["key"], tier=self._tier, scope=row["scope"],
                content=row["content"], importance=row["importance"],
                ttl=row["ttl"], created_at=row["created_at"],
                tags=row["tags"].split(",") if row["tags"] else [],
            )
        return None

    def _delete(self, key: str):
        conn = self._conn
        conn.execute(f"DELETE FROM mem_{self._tier} WHERE key = ?", (key,))
        conn.execute(f"DELETE FROM mem_{self._tier}_fts WHERE key = ?", (key,))

    def _cleanup_expired(self):
        now = int(time.time())
        conn = self._conn
        expired = conn.execute(
            f"SELECT key FROM mem_{self._tier} WHERE ttl > 0 AND ttl < ?", (now,)
        ).fetchall()
        for row in expired:
            conn.execute(f"DELETE FROM mem_{self._tier} WHERE key = ?", (row[0],))
            conn.execute(f"DELETE FROM mem_{self._tier}_fts WHERE key = ?", (row[0],))
        return len(expired)


# ─── Tier Stores ───

class EpisodicStore(_BaseStore):
    """情景记忆 - 会话历史 (24h TTL)"""

    def __init__(self, conn):
        super().__init__(conn, "episodic")

    async def search(self, query: str, token_budget: int = TOKEN_BUDGET_EPISODIC) -> list[MemoryEntry]:
        return self._search(query, token_budget)

    async def store(self, key: str, content: str, scope: str = "session"):
        self._save(key, content, scope=scope, ttl=int(time.time()) + EPISODIC_TTL)

    async def cleanup(self):
        n = self._cleanup_expired()
        if n:
            logger.debug(f"EpisodicStore: cleaned {n} expired entries")


class SemanticStore(_BaseStore):
    """语义记忆 - 事实与偏好 (永久)"""

    def __init__(self, conn):
        super().__init__(conn, "semantic")

    async def search(self, query: str, token_budget: int = TOKEN_BUDGET_SEMANTIC) -> list[MemoryEntry]:
        return self._search(query, token_budget)

    async def store(self, key: str, content: str, importance: int = 5, tags: list[str] = None):
        self._save(key, content, importance=importance,
                   tags=",".join(tags) if tags else "")

    async def get(self, key: str) -> Optional[MemoryEntry]:
        return self._get(key)


class ProceduralStore(_BaseStore):
    """程序记忆 - 技能与工作流 (永久)"""

    def __init__(self, conn):
        super().__init__(conn, "procedural")

    async def search(self, query: str, token_budget: int = TOKEN_BUDGET_PROCEDURAL) -> list[MemoryEntry]:
        return self._search(query, token_budget)

    async def store(self, key: str, content: str, tags: list[str] = None):
        self._save(key, content, importance=10,
                   tags=",".join(tags) if tags else "")


# ─── Main MemorySystem ───

class MemorySystem:
    """
    统一记忆系统入口。

    原则: 每次 recall 都是独立快照重建，不维护连续状态。

    用法:
        mem = MemorySystem(":memory:")
        result = await mem.recall("用户的请求")
        # result.episodic  → 相关历史
        # result.semantic  → 已知事实
        # result.procedural → 可用技能
    """

    def __init__(self, db_path: str = ""):
        if not db_path:
            db_path = str(Path.home() / ".vthelper" / "memory.db")
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self.episodic = EpisodicStore(self._conn)
        self.semantic = SemanticStore(self._conn)
        self.procedural = ProceduralStore(self._conn)
        logger.info(f"MemorySystem initialized at {db_path}")

    async def recall(self, query: str, max_tokens: int = TOKEN_BUDGET_TOTAL) -> RecallResult:
        """检索所有相关记忆，按预算截断"""
        episodic = await self.episodic.search(query)
        semantic = await self.semantic.search(query)
        procedural = await self.procedural.search(query)
        total = (_estimate_tokens(e.content) for e in episodic + semantic + procedural)
        return RecallResult(
            episodic=episodic, semantic=semantic, procedural=procedural,
            total_tokens=sum(total),
        )

    async def remember(self, key: str, content: str, importance: int = 5, tags: list[str] = None):
        """存储语义记忆（用户显式要求记住）"""
        await self.semantic.store(key, content, importance, tags)

    async def forget(self, key: str):
        """删除指定记忆"""
        self.semantic._delete(key)

    async def store_session(self, session_id: str, messages: list):
        """存储一次会话到情景记忆"""
        content = json.dumps(messages, ensure_ascii=False, default=str)
        await self.episodic.store(f"session_{session_id}", content)

    async def cleanup(self):
        """清理过期条目"""
        await self.episodic.cleanup()
