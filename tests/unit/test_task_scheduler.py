from __future__ import annotations

import asyncio
import unittest

from core.runtime import ScheduledTaskStatus, TaskScheduler


class TaskSchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def test_scheduler_runs_delayed_tasks_in_creation_order(self) -> None:
        scheduler = TaskScheduler()
        calls: list[str] = []

        async def first() -> None:
            calls.append("first")

        async def second() -> None:
            calls.append("second")

        first_id = scheduler.schedule(first, delay_seconds=0.001, name="first")
        second_id = scheduler.schedule(second, delay_seconds=0.001, name="second")

        await asyncio.sleep(0.02)

        self.assertEqual(calls, ["first", "second"])
        self.assertEqual(scheduler.task_info(first_id).status, ScheduledTaskStatus.COMPLETED)
        self.assertEqual(scheduler.task_info(second_id).status, ScheduledTaskStatus.COMPLETED)

    async def test_scheduler_cancels_periodic_task(self) -> None:
        scheduler = TaskScheduler()
        calls: list[str] = []

        async def periodic() -> None:
            calls.append("tick")

        task_id = scheduler.schedule_periodic(periodic, interval_seconds=0.01)
        await asyncio.sleep(0.02)

        cancelled = scheduler.cancel(task_id)
        await asyncio.sleep(0)

        self.assertTrue(cancelled)
        self.assertGreaterEqual(len(calls), 1)
        self.assertEqual(scheduler.task_info(task_id).status, ScheduledTaskStatus.CANCELLED)
