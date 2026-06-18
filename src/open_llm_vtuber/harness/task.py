import time
from typing import Optional, Dict, Any, List
from loguru import logger


class Task:
    """
    A tree-shaped task. Matches MiMoCode T1, T1.1, T1.2 system.

    Each task has:
    - tree_id like "T1.1.2" showing position in tree
    - summary describing the task
    - status: open | in_progress | done | blocked
    - parent / children for tree structure
    - optional owner (actor_id)
    """

    def __init__(
        self,
        summary: str,
        task_id: Optional[str] = None,
        parent_id: Optional[str] = None,
    ):
        self.task_id = task_id or self._generate_id()
        self.summary = summary
        self.parent_id = parent_id
        self.status = "open"
        self.owner: Optional[str] = None
        self.children: List[str] = []
        self.created_at = time.time()
        self.updated_at = time.time()
        self.metadata: Dict[str, Any] = {}

    def _generate_id(self) -> str:
        return f"T{int(time.time() * 1000) % 10000}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "summary": self.summary,
            "status": self.status,
            "parent_id": self.parent_id,
            "children": self.children,
            "owner": self.owner,
        }


class TaskTracker:
    """
    Tracks all tasks in a tree structure.
    Handles: create, update, tree display, query.
    """

    def __init__(self):
        self._tasks: Dict[str, Task] = {}
        self._counter = 0

    def create(self, summary: str, parent_id: Optional[str] = None) -> Task:
        """Create a new task. Generates tree ID like T1, T1.1, T1.2"""
        self._counter += 1
        if parent_id:
            parent = self._tasks.get(parent_id)
            if parent:
                child_num = len(parent.children) + 1
                task_id = f"{parent_id}.{child_num}"
            else:
                task_id = f"T{self._counter}"
        else:
            task_id = f"T{self._counter}"

        task = Task(summary, task_id=task_id, parent_id=parent_id)
        self._tasks[task_id] = task

        if parent_id and parent_id in self._tasks:
            self._tasks[parent_id].children.append(task_id)

        logger.info(f"Task created: {task_id} - {summary[:50]}")
        return task

    def update(self, task_id: str, status: str, owner: str = None):
        """Update task status."""
        task = self._tasks.get(task_id)
        if task:
            task.status = status
            task.updated_at = time.time()
            if owner:
                task.owner = owner

    def get(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def get_tree(self) -> List[Dict[str, Any]]:
        """Get all tasks as a flat list with tree info."""
        return [t.to_dict() for t in self._tasks.values()]

    def get_open(self) -> List[Task]:
        return [t for t in self._tasks.values() if t.status == "open"]

    def get_by_owner(self, actor_id: str) -> List[Task]:
        return [t for t in self._tasks.values() if t.owner == actor_id]
