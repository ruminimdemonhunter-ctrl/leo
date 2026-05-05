from __future__ import annotations

from pathlib import Path

from core.events import Event, EventBus
from core.runtime.recovery_coordinator import RecoveryCoordinator
from core.shared.enums import EventType
from intelligence.planning.durable_plan_store import DurablePlanStore
from intelligence.planning.plan_checkpoint import PlanCheckpoint
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


def test_interrupted_safe_plan_is_restored_as_resumable(sandbox_tmp_path: Path) -> None:
    bus = EventBus()
    store = DurablePlanStore(sandbox_tmp_path / "plans.db")
    step = PlanStep.create(
        step_id="s1",
        action_type="process.inspect",
        target="system",
        status=PlanStepStatus.RUNNING,
    )
    plan = PlanGraph.create(plan_id="p1", goal_type="process.inspect", steps=(step,))
    store.create_checkpoint(
        PlanCheckpoint.create(
            plan_id="p1",
            execution_snapshot=plan.to_dict(),
            verification_snapshot={"s1": "interrupted"},
        ),
        plan=plan,
    )

    result = RecoveryCoordinator(bus, durable_plan_store=store).recover_incomplete_plans()[0]
    recovered = store.get_plan("p1")

    assert result.recovered is True
    assert result.resumable_steps == ("s1",)
    assert recovered.step_by_id("s1").status == PlanStepStatus.READY


def test_dangerous_interrupted_step_is_blocked(sandbox_tmp_path: Path) -> None:
    store = DurablePlanStore(sandbox_tmp_path / "plans.db")
    step = PlanStep.create(
        step_id="s1",
        action_type="filesystem.delete",
        target="important",
        status=PlanStepStatus.RUNNING,
    )
    plan = PlanGraph.create(plan_id="p1", goal_type="filesystem.delete", steps=(step,))
    store.persist_plan(plan)

    result = RecoveryCoordinator(EventBus(), durable_plan_store=store).recover_incomplete_plans()[0]
    recovered = store.get_plan("p1")

    assert result.blocked_steps == ("s1",)
    assert recovered.step_by_id("s1").status == PlanStepStatus.BLOCKED


def test_recovery_event_flow(sandbox_tmp_path: Path) -> None:
    bus = EventBus()
    seen: list[str] = []
    bus.register_global(lambda event: seen.append(event.event_type))
    store = DurablePlanStore(sandbox_tmp_path / "plans.db")
    plan = PlanGraph.create(
        plan_id="p1",
        goal_type="process.inspect",
        steps=(
            PlanStep.create(
                step_id="s1",
                action_type="process.inspect",
                target="system",
                status=PlanStepStatus.READY,
            ),
        ),
    )
    store.persist_plan(plan)

    RecoveryCoordinator(bus, durable_plan_store=store).recover_incomplete_plans()

    assert EventType.PLAN_CHECKPOINT_CREATED.value in seen
    assert EventType.PLAN_RECOVERED.value in seen
