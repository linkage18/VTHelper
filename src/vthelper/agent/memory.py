import json
import os
import sqlite3
import time
from pathlib import Path
from typing import List, Optional, Dict, Any
from loguru import logger


class MemoryStore:
    """SQLite FTS5 persistent memory store."""

    MEMORY_DIR = Path.home() / ".vthelper" / "memory"

    def __init__(self, db_path: Optional[str] = None):
        if db_path:
            self._db_path = db_path
        else:
            self.MEMORY_DIR.mkdir(parents=True, exist_ok=True)
            self._db_path = str(self.MEMORY_DIR / "memory.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT NOT NULL UNIQUE,
                    scope TEXT NOT NULL DEFAULT 'global',
                    type TEXT NOT NULL DEFAULT 'memory',
                    body TEXT NOT NULL,
                    created_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            try:
                conn.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                    USING fts5(body, content=memories, content_rowid=id)
                """)
            except sqlite3.OperationalError:
                pass

    def save(self, key: str, body: str, scope: str = "global", type: str = "memory"):
        now = int(time.time())
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                INSERT INTO memories (key, scope, type, body, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET body=excluded.body, created_at=excluded.created_at
            """, (key, scope, type, body, now))
            conn.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        terms = " OR ".join(f'"{t}"' for t in query.split() if len(t) > 1)
        if not terms:
            return []
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT m.*, rank FROM memories_fts
                JOIN memories m ON memories_fts.rowid = m.id
                WHERE memories_fts MATCH ?
                ORDER BY rank LIMIT ?
            """, (terms, limit)).fetchall()
            return [dict(r) for r in rows]

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM memories WHERE key = ?", (key,)).fetchone()
            return dict(row) if row else None

    def delete(self, key: str):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM memories WHERE key = ?", (key,))
            conn.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
