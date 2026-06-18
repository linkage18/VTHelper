import json
import time
from typing import Optional, Dict, Any, List
from loguru import logger
from .memory_store import MemoryStore


class SessionCheckpoint:
    """
    Session save/restore system.
    Stores conversation snapshots for later reconstruction.
    """

    def __init__(self, memory_store: MemoryStore):
        self._memory = memory_store

    def save(self, session_id: str, context: Dict[str, Any]):
        """Save a session snapshot."""
        body = json.dumps(context, ensure_ascii=False, default=str)
        self._memory.save(
            path=f"sessions/{session_id}/checkpoint.json",
            body=body,
            scope="sessions",
            scope_id=session_id,
            type="checkpoint",
        )

    def load(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Load a session snapshot."""
        entry = self._memory.get(f"sessions/{session_id}/checkpoint.json")
        if entry:
            try:
                return json.loads(entry["body"])
            except json.JSONDecodeError:
                logger.error(f"Failed to parse checkpoint for session {session_id}")
        return None

    def save_notes(self, session_id: str, notes: str):
        """Save session notes."""
        self._memory.save(
            path=f"sessions/{session_id}/notes.md",
            body=notes,
            scope="sessions",
            scope_id=session_id,
            type="notes",
        )

    def load_notes(self, session_id: str) -> Optional[str]:
        """Load session notes."""
        entry = self._memory.get(f"sessions/{session_id}/notes.md")
        return entry["body"] if entry else None


class SessionContext:
    """
    Per-session context manager.
    Tracks conversation state, checkpoint status, and memory.
    """

    def __init__(self, session_id: str, memory_store: MemoryStore):
        self.session_id = session_id
        self._memory = memory_store
        self._checkpoint = SessionCheckpoint(memory_store)
        self._data: Dict[str, Any] = {
            "history": [],
            "tasks": [],
            "notes": "",
            "created_at": time.time(),
            "updated_at": time.time(),
        }

    @property
    def notes(self) -> str:
        return self._data.get("notes", "")

    @notes.setter
    def notes(self, value: str):
        self._data["notes"] = value

    def add_history(self, role: str, content: str):
        """Add a message to session history."""
        self._data["history"].append({
            "role": role,
            "content": content,
            "timestamp": time.time(),
        })
        self._data["updated_at"] = time.time()

    def get_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent conversation history."""
        return self._data["history"][-limit:]

    async def checkpoint(self):
        """Save current session state."""
        self._checkpoint.save(self.session_id, self._data)
        if self._data.get("notes"):
            self._checkpoint.save_notes(self.session_id, self._data["notes"])
        logger.debug(f"Session {self.session_id} checkpoint saved")

    async def restore(self) -> bool:
        """Restore session state from last checkpoint."""
        data = self._checkpoint.load(self.session_id)
        if data:
            self._data = data
            notes = self._checkpoint.load_notes(self.session_id)
            if notes:
                self._data["notes"] = notes
            logger.info(f"Session {self.session_id} restored from checkpoint")
            return True
        logger.debug(f"No checkpoint found for session {self.session_id}")
        return False

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of session state for context injection."""
        return {
            "session_id": self.session_id,
            "message_count": len(self._data["history"]),
            "task_count": len(self._data["tasks"]),
            "has_notes": bool(self._data.get("notes")),
        }
