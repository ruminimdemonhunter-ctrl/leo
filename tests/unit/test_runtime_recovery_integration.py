from __future__ import annotations

import asyncio
from pathlib import Path

from core.events import EventBus
from core.runtime import RecoveryCoordinator, RuntimeManager, RuntimeStatus
from intelligence.planning.durable_plan_store import DurablePlanStore
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


def test_runtime_startup_recovers_incomplete_plans(sandbox_tmp_path: Path) -> None:
    async def _run() -> None:
        bus = EventBus()
        store = DurablePlanStore(sandbox_tmp_path / "plans.db")
        plan = PlanGraph.create(
            plan_id="p1",
            goal_type="process.inspect",
            steps=(
                PlanStep.create(
                    step_id="s1",
                    action_type="process.inspect",
                    target="system",
                    status=PlanStepStatus.RUNNING,
                ),
            ),
        )
        store.persist_plan(plan)
        recovery = RecoveryCoordinator(bus, durable_plan_store=store)
        manager = RuntimeManager(event_bus=bus, recovery_coordinator=recovery)

        await manager.async_start()

        assert manager.state.status == RuntimeStatus.RUNNING
        assert recovery.last_results[0].resumable_steps == ("s1",)

        await manager.async_shutdown()

    asyncio.run(_run())
