from __future__ import annotations

from pathlib import Path

from intelligence.planning.durable_plan_store import DurablePlanStore
from intelligence.planning.plan_checkpoint import PlanCheckpoint
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


def test_persists_plan_and_loads_incomplete_plans(sandbox_tmp_path: Path) -> None:
    store = DurablePlanStore(sandbox_tmp_path / "plans.db")
    plan = PlanGraph.create(
        plan_id="p1",
        goal_type="process.inspect",
        steps=(PlanStep.create(step_id="s1", action_type="process.inspect", target="system"),),
    )

    store.persist_plan(plan)

    assert store.get_plan("p1").plan_id == "p1"
    assert store.load_incomplete_plans()[0].plan_id == "p1"


def test_checkpoint_persistence(sandbox_tmp_path: Path) -> None:
    store = DurablePlanStore(sandbox_tmp_path / "plans.db")
    step = PlanStep.create(
        step_id="s1",
        action_type="process.inspect",
        target="system",
        status=PlanStepStatus.RUNNING,
    )
    plan = PlanGraph.create(plan_id="p1", goal_type="process.inspect", steps=(step,))
    checkpoint = PlanCheckpoint.create(
        plan_id="p1",
        execution_snapshot=plan.to_dict(),
        verification_snapshot={"s1": "interrupted"},
    )

    store.create_checkpoint(checkpoint, plan=plan)

    assert store.latest_checkpoint("p1").checkpoint_id == checkpoint.checkpoint_id
    assert len(store.checkpoints("p1")) == 1
