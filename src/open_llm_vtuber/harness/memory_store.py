import json
import os
import sqlite3
import time
from pathlib import Path
from typing import List, Optional, Dict, Any
from loguru import logger


class MemoryStore:
    """
    SQLite FTS5 persistent memory store.
    Matches MiMoCode memory/ system.

    Stores: memories, checkpoints, notes, task progress
    Supports: FTS5 full-text search, reconcile, budgeted reads
    """

    MEMORY_DIR = Path.home() / ".helper-vtuber" / "memory"

    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            self.MEMORY_DIR.mkdir(parents=True, exist_ok=True)
            db_path = self.MEMORY_DIR / "memory.db"
        self._db_path = str(db_path)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memory_fts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    scope TEXT NOT NULL DEFAULT 'global',
                    scope_id TEXT NOT NULL DEFAULT '',
                    type TEXT NOT NULL DEFAULT 'memory',
                    body TEXT NOT NULL,
                    fingerprint TEXT NOT NULL DEFAULT '',
                    last_indexed_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_scope
                ON memory_fts(scope, scope_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_type
                ON memory_fts(type)
            """)
            # FTS5 virtual table (external content)
            try:
                conn.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts_idx
                    USING fts5(body, content=memory_fts, content_rowid=id)
                """)
            except sqlite3.OperationalError:
                pass  # already exists
            logger.debug(f"MemoryStore initialized at {self._db_path}")

    # ====== CRUD ======

    def save(self, path: str, body: str, scope: str = "global",
             scope_id: str = "", type: str = "memory") -> bool:
        """Save or update a memory entry."""
        fingerprint = str(hash(body))
        now = int(time.time())
        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute("""
                    INSERT INTO memory_fts (path, scope, scope_id, type, body, fingerprint, last_indexed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        body=excluded.body,
                        fingerprint=excluded.fingerprint,
                        last_indexed_at=excluded.last_indexed_at,
                        type=CASE WHEN excluded.type != '' THEN excluded.type ELSE memory_fts.type END
                """, (path, scope, scope_id, type, body, fingerprint, now))
                # Rebuild FTS5 index after insert/update
                conn.execute("INSERT INTO memory_fts_idx(memory_fts_idx) VALUES('rebuild')")
            return True
        except Exception as e:
            logger.error(f"MemoryStore save error: {e}")
            return False

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        """Get a memory entry by path."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM memory_fts WHERE path = ?", (path,)
                ).fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"MemoryStore get error: {e}")
            return None

    def delete(self, path: str) -> bool:
        """Delete a memory entry."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute("DELETE FROM memory_fts WHERE path = ?", (path,))
                conn.execute("INSERT INTO memory_fts_idx(memory_fts_idx) VALUES('rebuild')")
            return True
        except Exception as e:
            logger.error(f"MemoryStore delete error: {e}")
            return False

    # ====== FTS5 Search ======

    def search(self, query: str, scope: str = None,
               limit: int = 10) -> List[Dict[str, Any]]:
        """FTS5 full-text search with BM25 ranking."""
        try:
            # Sanitize query for FTS5
            terms = " OR ".join(
                f'"{t}"' for t in query.split()
                if len(t) > 1
            )
            if not terms:
                return []

            with sqlite3.connect(self._db_path) as conn:
                conn.row_factory = sqlite3.Row
                sql = """
                    SELECT m.*, rank FROM memory_fts_idx
                    JOIN memory_fts m ON memory_fts_idx.rowid = m.id
                    WHERE memory_fts_idx MATCH ?
                """
                params = [terms]
                if scope:
                    sql += " AND m.scope = ?"
                    params.append(scope)
                sql += " ORDER BY rank LIMIT ?"
                params.append(limit)

                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"MemoryStore search error: {e}")
            return []

    # ====== Reconcile (sync disk files to index) ======

    def reconcile(self, base_dir: Optional[Path] = None) -> Dict[str, int]:
        """Scan directory for .md files and sync to FTS5 index."""
        base = base_dir or self.MEMORY_DIR
        indexed = 0
        pruned = 0

        if not base.exists():
            return {"indexed": 0, "pruned": 0}

        # Track seen paths for pruning
        seen_paths = set()

        for fpath in base.rglob("*.md"):
            rel_path = str(fpath.relative_to(self.MEMORY_DIR.parent))
            seen_paths.add(rel_path)

            fingerprint = str(hash(fpath.read_text(encoding="utf-8", errors="replace")))
            existing = self.get(rel_path)
            if existing and existing["fingerprint"] == fingerprint:
                continue  # unchanged

            self.save(
                path=rel_path,
                body=fpath.read_text(encoding="utf-8", errors="replace"),
                scope="projects" if "projects" in rel_path else "global",
                scope_id=fpath.parent.name,
            )
            indexed += 1

        return {"indexed": indexed, "pruned": pruned}

    # ====== Budgeted Read ======

    def read_budgeted(self, max_tokens: int = 4000,
                      scope: str = None) -> str:
        """Read most relevant memories within token budget."""
        entries = self.search("", scope=scope, limit=20) if scope else []
        # Fall back to listing recent if no search query
        if not entries:
            try:
                with sqlite3.connect(self._db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    rows = conn.execute("""
                        SELECT * FROM memory_fts ORDER BY last_indexed_at DESC LIMIT 10
                    """).fetchall()
                    entries = [dict(r) for r in rows]
            except Exception as e:
                logger.error(f"MemoryStore list error: {e}")

        # Rough token estimation (4 chars ~= 1 token)
        result = []
        token_count = 0
        for entry in entries:
            entry_tokens = len(entry.get("body", "")) // 4
            if token_count + entry_tokens > max_tokens:
                break
            result.append(f"--- {entry['path']} (type: {entry['type']}) ---")
            result.append(entry["body"][:2000])  # cap per-entry length
            token_count += entry_tokens

        return "\n".join(result)
