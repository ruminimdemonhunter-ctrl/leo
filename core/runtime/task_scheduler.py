from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from itertools import count
from typing import Any


ScheduledCallable = Callable[[], Awaitable[Any]]


class ScheduledTaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ScheduledTaskInfo:
    task_id: str
    name: str
    status: ScheduledTaskStatus
    created_at: datetime
    updated_at: datetime
    interval_seconds: float | None = None
    error: str | None = None


class TaskScheduler:
    """Lightweight asyncio scheduler for delayed and periodic runtime work."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._task_info: dict[str, ScheduledTaskInfo] = {}
        self._counter = count(1)

    def schedule(
        self,
        task_factory: ScheduledCallable,
        *,
        delay_seconds: float = 0.0,
        name: str | None = None,
    ) -> str:
        task_id = self._next_task_id()
        task_name = name or task_id
        self._set_info(task_id, task_name, ScheduledTaskStatus.PENDING)
        self._tasks[task_id] = asyncio.create_task(
            self._run_once(task_id, task_name, task_factory, delay_seconds)
        )
        return task_id

    def schedule_periodic(
        self,
        task_factory: ScheduledCallable,
        *,
        interval_seconds: float,
        initial_delay_seconds: float = 0.0,
        name: str | None = None,
    ) -> str:
        task_id = self._next_task_id()
        task_name = name or task_id
        self._set_info(
            task_id,
            task_name,
            ScheduledTaskStatus.PENDING,
            interval_seconds=interval_seconds,
        )
        self._tasks[task_id] = asyncio.create_task(
            self._run_periodic(
                task_id,
                task_name,
                task_factory,
                interval_seconds,
                initial_delay_seconds,
            )
        )
        return task_id

    def cancel(self, task_id: str) -> bool:
        task = self._tasks.get(task_id)
        if task is None or task.done():
            return False
        task.cancel()
        info = self._task_info[task_id]
        self._set_info(
            task_id,
            info.name,
            ScheduledTaskStatus.CANCELLED,
            interval_seconds=info.interval_seconds,
        )
        return True

    async def cancel_all(self) -> None:
        for task_id in tuple(self._tasks):
            self.cancel(task_id)
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    def task_info(self, task_id: str) -> ScheduledTaskInfo | None:
        return self._task_info.get(task_id)

    def list_tasks(self) -> tuple[ScheduledTaskInfo, ...]:
        return tuple(self._task_info[task_id] for task_id in sorted(self._task_info))

    async def _run_once(
        self,
        task_id: str,
        name: str,
        task_factory: ScheduledCallable,
        delay_seconds: float,
    ) -> None:
        try:
            if delay_seconds > 0:
                await asyncio.sleep(delay_seconds)
            self._set_info(task_id, name, ScheduledTaskStatus.RUNNING)
            await task_factory()
            self._set_info(task_id, name, ScheduledTaskStatus.COMPLETED)
        except asyncio.CancelledError:
            self._set_info(task_id, name, ScheduledTaskStatus.CANCELLED)
            raise
        except Exception as error:
            self._set_info(task_id, name, ScheduledTaskStatus.FAILED, error=str(error))

    async def _run_periodic(
        self,
        task_id: str,
        name: str,
        task_factory: ScheduledCallable,
        interval_seconds: float,
        initial_delay_seconds: float,
    ) -> None:
        try:
            if initial_delay_seconds > 0:
                await asyncio.sleep(initial_delay_seconds)
            while True:
                self._set_info(
                    task_id,
                    name,
                    ScheduledTaskStatus.RUNNING,
                    interval_seconds=interval_seconds,
                )
                await task_factory()
                self._set_info(
                    task_id,
                    name,
                    ScheduledTaskStatus.PENDING,
                    interval_seconds=interval_seconds,
                )
                await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            self._set_info(
                task_id,
                name,
                ScheduledTaskStatus.CANCELLED,
                interval_seconds=interval_seconds,
            )
            raise
        except Exception as error:
            self._set_info(
                task_id,
                name,
                ScheduledTaskStatus.FAILED,
                interval_seconds=interval_seconds,
                error=str(error),
            )

    def _next_task_id(self) -> str:
        return f"scheduled.{next(self._counter):06d}"

    def _set_info(
        self,
        task_id: str,
        name: str,
        status: ScheduledTaskStatus,
        *,
        interval_seconds: float | None = None,
        error: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        existing = self._task_info.get(task_id)
        self._task_info[task_id] = ScheduledTaskInfo(
            task_id=task_id,
            name=name,
            status=status,
            created_at=existing.created_at if existing else now,
            updated_at=now,
            interval_seconds=interval_seconds,
            error=error,
        )
