from __future__ import annotations

from dataclasses import dataclass, replace

from core.events import Event, EventBus
from core.shared.enums import EventType
from intelligence.planning.durable_plan_store import DurablePlanStore
from intelligence.planning.plan_checkpoint import PlanCheckpoint
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


SAFE_RESUMABLE_ACTIONS = frozenset(
    {
        "process.inspect",
        "filesystem.read",
        "filesystem.list",
        "system.performance.analysis",
    }
)


@dataclass(frozen=True, slots=True)
class RecoveryResult:
    plan_id: str
    recovered: bool
    resumable_steps: tuple[str, ...]
    blocked_steps: tuple[str, ...]
    reason: str | None = None


class RecoveryCoordinator:
    """Deterministically reconciles durable incomplete plans on runtime startup."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        durable_plan_store: DurablePlanStore | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._store = durable_plan_store or DurablePlanStore()
        self._last_results: tuple[RecoveryResult, ...] = ()

    @property
    def durable_plan_store(self) -> DurablePlanStore:
        return self._store

    @property
    def last_results(self) -> tuple[RecoveryResult, ...]:
        return self._last_results

    async def recover_on_startup(self) -> None:
        self.recover_incomplete_plans()

    def recover_incomplete_plans(self) -> tuple[RecoveryResult, ...]:
        results: list[RecoveryResult] = []
        for plan in self._store.load_incomplete_plans():
            try:
                results.append(self.recover_plan(plan))
            except Exception as error:
                result = RecoveryResult(
                    plan_id=plan.plan_id,
                    recovered=False,
                    resumable_steps=(),
                    blocked_steps=tuple(step.step_id for step in plan.steps),
                    reason=str(error),
                )
                results.append(result)
                self._dispatch(EventType.PLAN_RECOVERY_FAILED.value, {"plan_id": plan.plan_id, "error": str(error)})
        self._last_results = tuple(results)
        return self._last_results

    def recover_plan(self, plan: PlanGraph) -> RecoveryResult:
        checkpoint = self._store.latest_checkpoint(plan.plan_id)
        recovered_plan, resumable_steps, blocked_steps = self._reconcile_plan(plan, checkpoint)

        recovery_checkpoint = PlanCheckpoint.create(
            plan_id=recovered_plan.plan_id,
            execution_snapshot=recovered_plan.to_dict(),
            verification_snapshot=checkpoint.verification_snapshot if checkpoint else {},
            recovery_metadata={
                "source": "recovery.coordinator",
                "resumable_steps": list(resumable_steps),
                "blocked_steps": list(blocked_steps),
            },
        )
        self._store.create_checkpoint(recovery_checkpoint, plan=recovered_plan)
        self._dispatch(
            EventType.PLAN_CHECKPOINT_CREATED.value,
            {
                "plan_id": recovered_plan.plan_id,
                "checkpoint_id": recovery_checkpoint.checkpoint_id,
                "recovery": True,
            },
        )
        self._dispatch(
            EventType.PLAN_RECOVERED.value,
            {
                "plan_id": recovered_plan.plan_id,
                "resumable_steps": list(resumable_steps),
                "blocked_steps": list(blocked_steps),
            },
        )
        return RecoveryResult(
            plan_id=recovered_plan.plan_id,
            recovered=True,
            resumable_steps=resumable_steps,
            blocked_steps=blocked_steps,
        )

    def _reconcile_plan(
        self,
        plan: PlanGraph,
        checkpoint: PlanCheckpoint | None,
    ) -> tuple[PlanGraph, tuple[str, ...], tuple[str, ...]]:
        working_plan = plan
        resumable_steps: list[str] = []
        blocked_steps: list[str] = []
        verification_snapshot = checkpoint.verification_snapshot if checkpoint else {}

        for step in plan.steps:
            recovered_step, is_resumable, is_blocked = self._reconcile_step(step, verification_snapshot)
            working_plan = working_plan.update_step(recovered_step)
            if is_resumable:
                resumable_steps.append(step.step_id)
            if is_blocked:
                blocked_steps.append(step.step_id)

        return working_plan, tuple(resumable_steps), tuple(blocked_steps)

    def _reconcile_step(
        self,
        step: PlanStep,
        verification_snapshot: dict[str, object],
    ) -> tuple[PlanStep, bool, bool]:
        if step.status in {PlanStepStatus.COMPLETED, PlanStepStatus.FAILED, PlanStepStatus.BLOCKED}:
            return step, False, False

        if step.status in {PlanStepStatus.PENDING, PlanStepStatus.READY}:
            if _is_safe_step(step):
                return step, True, False
            return replace(step, status=PlanStepStatus.BLOCKED), False, True

        if step.status == PlanStepStatus.RUNNING:
            if _is_safe_step(step) and _verification_allows_resume(step, verification_snapshot):
                return replace(step, status=PlanStepStatus.READY), True, False
            return replace(step, status=PlanStepStatus.BLOCKED), False, True

        return replace(step, status=PlanStepStatus.BLOCKED), False, True

    def _dispatch(self, event_type: str, payload: dict[str, object]) -> None:
        self._event_bus.dispatch(
            Event.create(
                source="recovery.coordinator",
                event_type=event_type,
                payload=payload,
                tags=("recovery",),
            )
        )


def _is_safe_step(step: PlanStep) -> bool:
    return step.action_type in SAFE_RESUMABLE_ACTIONS


def _verification_allows_resume(step: PlanStep, verification_snapshot: dict[str, object]) -> bool:
    if step.verification_requirements:
        return False
    status = verification_snapshot.get(step.step_id)
    return status in {None, "not_started", "interrupted"}
