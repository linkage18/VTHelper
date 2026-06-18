import time
import uuid
from typing import Optional, Dict, Any, List
from loguru import logger
from .event_bus import EventBus


class Actor:
    """
    A sub-agent (actor) that can execute a task independently.
    Matches MiMoCode/OpenCode actor system.

    Actors are lightweight, have their own task, and communicate
    via inbox/event bus.
    """

    def __init__(
        self,
        agent_type: str,
        task: str,
        parent_id: Optional[str] = None,
        actor_id: Optional[str] = None,
    ):
        self.actor_id = actor_id or f"{agent_type}-{uuid.uuid4().hex[:6]}"
        self.agent_type = agent_type
        self.task = task
        self.parent_id = parent_id
        self.status = "pending"  # pending | running | completed | failed
        self.result: Optional[str] = None
        self.created_at = time.time()
        self.completed_at: Optional[float] = None

    async def run(self, loop_executor) -> str:
        """
        Execute the actor's task.
        loop_executor: callable that runs agent loop
        """
        self.status = "running"
        await EventBus.publish("actor.started", {
            "actor_id": self.actor_id,
            "type": self.agent_type,
            "task": self.task,
        })
        try:
            self.result = await loop_executor(self.task)
            self.status = "completed"
            self.completed_at = time.time()
            await EventBus.publish("actor.completed", {
                "actor_id": self.actor_id,
                "result": self.result,
            })
            return self.result
        except Exception as e:
            self.status = "failed"
            self.result = str(e)
            await EventBus.publish("actor.failed", {
                "actor_id": self.actor_id,
                "error": str(e),
            })
            return f"Error: {e}"


class ActorSystem:
    """
    Manages actor lifecycle: spawn, track, collect results.
    """

    def __init__(self):
        self._actors: Dict[str, Actor] = {}

    def spawn(
        self,
        agent_type: str,
        task: str,
        parent_id: Optional[str] = None,
    ) -> Actor:
        """Create and register a new sub-agent."""
        actor = Actor(agent_type, task, parent_id)
        self._actors[actor.actor_id] = actor
        logger.info(f"Actor spawned: {actor.actor_id} ({agent_type})")
        return actor

    def get(self, actor_id: str) -> Optional[Actor]:
        return self._actors.get(actor_id)

    def list(self, status: Optional[str] = None) -> List[Actor]:
        if status:
            return [a for a in self._actors.values() if a.status == status]
        return list(self._actors.values())

    def cleanup_completed(self, max_age: float = 3600):
        """Remove completed actors older than max_age seconds."""
        now = time.time()
        to_remove = [
            aid for aid, a in self._actors.items()
            if a.status in ("completed", "failed")
            and a.completed_at
            and (now - a.completed_at) > max_age
        ]
        for aid in to_remove:
            del self._actors[aid]
