import asyncio
from typing import Callable, Dict, Any, Optional
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger


class CronScheduler:
    """
    Cron-based task scheduler using APScheduler.
    Handles: auto greetings, reminders, periodic tasks.
    """

    def __init__(self):
        self._scheduler = AsyncIOScheduler()
        self._tasks: Dict[str, str] = {}

    def add_cron(self, task_id: str, cron_expr: str, func: Callable,
                 args: tuple = None, kwargs: dict = None):
        """
        Add a cron job.

        Args:
            task_id: unique identifier
            cron_expr: standard cron expression (minute hour day month day_of_week)
                       e.g. "0 8 * * *" = every day at 8:00
            func: async callable
        """
        parts = cron_expr.split()
        if len(parts) != 5:
            raise ValueError(f"Invalid cron expression: {cron_expr}")

        self._scheduler.add_job(
            func,
            "cron",
            id=task_id,
            minute=parts[0],
            hour=parts[1],
            day=parts[2],
            month=parts[3],
            day_of_week=parts[4],
            args=args or (),
            kwargs=kwargs or {},
            replace_existing=True,
        )
        self._tasks[task_id] = cron_expr
        logger.info(f"Cron job added: {task_id} ({cron_expr})")

    def add_interval(self, task_id: str, minutes: int, func: Callable,
                     args: tuple = None, kwargs: dict = None):
        """Add an interval-based job."""
        self._scheduler.add_job(
            func,
            "interval",
            id=task_id,
            minutes=minutes,
            args=args or (),
            kwargs=kwargs or {},
            replace_existing=True,
        )
        self._tasks[task_id] = f"every {minutes}min"
        logger.info(f"Interval job added: {task_id} (every {minutes}min)")

    def remove(self, task_id: str):
        """Remove a scheduled job."""
        if task_id in self._tasks:
            self._scheduler.remove_job(task_id)
            del self._tasks[task_id]

    def start(self):
        """Start the scheduler."""
        self._scheduler.start()
        logger.info(f"CronScheduler started with {len(self._tasks)} jobs")

    def stop(self):
        """Stop the scheduler."""
        self._scheduler.shutdown(wait=False)
