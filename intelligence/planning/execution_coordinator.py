from __future__ import annotations

from dataclasses import replace

from core.events import Event, EventBus
from core.shared.enums import EventType
from execution.core import ActionRequest, ActionRiskLevel, ExecutionManager, ExecutionResult
from intelligence.planning.durable_plan_store import DurablePlanStore
from intelligence.planning.plan_checkpoint import PlanCheckpoint
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus
from intelligence.reasoning.dependency_resolver import DependencyResolver
from intelligence.reasoning.reasoning_trace import ReasoningTrace
from intelligence.reasoning.recovery_manager import RecoveryManager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from memory.core.memory_manager import MemoryManager


class ExecutionCoordinator:
    """Executes plan steps through ExecutionManager while preserving safety validation boundaries."""

    def __init__(
        self,
        event_bus: EventBus,
        execution_manager: ExecutionManager,
        *,
        dependency_resolver: DependencyResolver | None = None,
        recovery_manager: RecoveryManager | None = None,
        durable_plan_store: DurablePlanStore | None = None,
        memory_manager: "MemoryManager | None" = None,
    ) -> None:
        self._event_bus = event_bus
        self._execution_manager = execution_manager
        self._resolver = dependency_resolver or DependencyResolver()
        self._recovery = recovery_manager or RecoveryManager(event_bus)
        self._durable_plan_store = durable_plan_store
        self._memory_manager = memory_manager

    def run(
        self,
        plan: PlanGraph,
        *,
        trace: ReasoningTrace,
        source_task_id: str | None = None,
    ) -> tuple[PlanGraph, tuple[ExecutionResult, ...], ReasoningTrace, tuple[ActionRequest, ...]]:
        ordered_ids = self._resolver.topological_order(plan)
        working_plan = plan
        results: list[ExecutionResult] = []
        actions: list[ActionRequest] = []
        working_trace = trace

        for step_id in ordered_ids:
            step = working_plan.step_by_id(step_id)
            if step is None:
                continue

            if any(
                dep_step is not None and dep_step.status in {PlanStepStatus.FAILED, PlanStepStatus.BLOCKED}
                for dep_step in (working_plan.step_by_id(dep) for dep in step.dependencies)
            ):
                blocked_step = replace(step, status=PlanStepStatus.BLOCKED)
                working_plan = working_plan.update_step(blocked_step)
                self._checkpoint(
                    working_plan,
                    recovery_metadata={"reason": "dependency_blocked", "step_id": step.step_id},
                )
                working_trace = working_trace.with_failure(
                    {
                        "step_id": step.step_id,
                        "reason": "dependency_blocked",
                    }
                )
                continue

            attempt_step = replace(step, status=PlanStepStatus.RUNNING)
            working_plan = working_plan.update_step(attempt_step)
            self._checkpoint(
                working_plan,
                recovery_metadata={"stage": "step_started", "step_id": step.step_id},
            )
            self._event_bus.dispatch(
                Event.create(
                    source="execution.coordinator",
                    event_type=EventType.PLAN_STEP_STARTED.value,
                    payload={"plan_id": plan.plan_id, "step_id": step.step_id},
                )
            )
            working_trace = working_trace.with_step_transition(
                {"step_id": step.step_id, "from": step.status.value, "to": PlanStepStatus.RUNNING.value}
            )

            execution_result, action_request = self._execute_step(attempt_step, source_task_id=source_task_id)
            actions.append(action_request)
            results.append(execution_result)

            status_after = PlanStepStatus.COMPLETED if execution_result.success else PlanStepStatus.FAILED
            updated_step = replace(attempt_step, status=status_after)
            working_plan = working_plan.update_step(updated_step)
            self._checkpoint(
                working_plan,
                verification_snapshot={step.step_id: execution_result.verification_status.value},
                recovery_metadata={
                    "stage": "step_finished",
                    "step_id": step.step_id,
                    "execution_id": execution_result.execution_id,
                },
            )

            if execution_result.success:
                self._event_bus.dispatch(
                    Event.create(
                        source="execution.coordinator",
                        event_type=EventType.PLAN_STEP_COMPLETED.value,
                        payload={
                            "plan_id": plan.plan_id,
                            "step_id": step.step_id,
                            "execution_id": execution_result.execution_id,
                        },
                    )
                )
            else:
                self._event_bus.dispatch(
                    Event.create(
                        source="execution.coordinator",
                        event_type=EventType.PLAN_STEP_FAILED.value,
                        payload={
                            "plan_id": plan.plan_id,
                            "step_id": step.step_id,
                            "execution_id": execution_result.execution_id,
                            "error": execution_result.error,
                        },
                    )
                )
                working_trace = working_trace.with_failure(
                    {
                        "step_id": step.step_id,
                        "execution_id": execution_result.execution_id,
                        "error": execution_result.error,
                    }
                )

                decision = self._recovery.decide_retry(
                    step_id=step.step_id,
                    current_retry_count=step.retry_count,
                    error=execution_result.error,
                )
                if decision.should_retry:
                    retry_step = replace(updated_step, retry_count=decision.next_retry_count, status=PlanStepStatus.READY)
                    working_plan = working_plan.update_step(retry_step)
                    self._checkpoint(
                        working_plan,
                        recovery_metadata={
                            "stage": "retry_scheduled",
                            "step_id": step.step_id,
                            "retry_count": decision.next_retry_count,
                        },
                    )
                    working_trace = working_trace.with_retry(
                        {
                            "step_id": step.step_id,
                            "retry_count": decision.next_retry_count,
                            "reason": decision.reason,
                        }
                    )

                    retry_result, retry_action = self._execute_step(retry_step, source_task_id=source_task_id)
                    actions.append(retry_action)
                    results.append(retry_result)

                    retry_status = PlanStepStatus.COMPLETED if retry_result.success else PlanStepStatus.FAILED
                    working_plan = working_plan.update_step(replace(retry_step, status=retry_status))
                    self._checkpoint(
                        working_plan,
                        verification_snapshot={step.step_id: retry_result.verification_status.value},
                        recovery_metadata={
                            "stage": "retry_finished",
                            "step_id": step.step_id,
                            "execution_id": retry_result.execution_id,
                        },
                    )
                    if not retry_result.success:
                        working_trace = working_trace.with_failure(
                            {
                                "step_id": step.step_id,
                                "execution_id": retry_result.execution_id,
                                "error": retry_result.error,
                                "retry": True,
                            }
                        )

            working_trace = working_trace.with_verification(
                {
                    "step_id": step.step_id,
                    "verification_status": execution_result.verification_status.value,
                }
            )

        working_plan = self._resolver.apply_blocked_status(working_plan)
        self._checkpoint(working_plan, recovery_metadata={"stage": "plan_execution_completed"})
        self._event_bus.dispatch(
            Event.create(
                source="execution.coordinator",
                event_type=EventType.PLAN_EXECUTION_COMPLETED.value,
                payload={
                    "plan_id": plan.plan_id,
                    "execution_state": working_plan.execution_state(),
                },
            )
        )
        return working_plan, tuple(results), working_trace, tuple(actions)

    def _execute_step(self, step: PlanStep, *, source_task_id: str | None) -> tuple[ExecutionResult, ActionRequest]:
        action_request = ActionRequest.create(
            action_type=step.action_type,
            target=step.target,
            parameters=step.parameters,
            risk_level=_risk_for_action(step.action_type),
            source_task_id=source_task_id,
            tags=step.tags,
        )
        return self._execution_manager.execute(action_request), action_request

    def _checkpoint(
        self,
        plan: PlanGraph,
        *,
        verification_snapshot: dict[str, object] | None = None,
        recovery_metadata: dict[str, object] | None = None,
    ) -> PlanCheckpoint | None:
        if self._durable_plan_store is None:
            return None

        checkpoint = PlanCheckpoint.create(
            plan_id=plan.plan_id,
            execution_snapshot=plan.to_dict(),
            verification_snapshot=verification_snapshot or {},
            recovery_metadata=recovery_metadata or {},
        )
        self._durable_plan_store.create_checkpoint(checkpoint, plan=plan)
        if self._memory_manager is not None:
            self._memory_manager.persist_plan_checkpoint(checkpoint)
        self._event_bus.dispatch(
            Event.create(
                source="execution.coordinator",
                event_type=EventType.PLAN_CHECKPOINT_CREATED.value,
                payload={
                    "plan_id": plan.plan_id,
                    "checkpoint_id": checkpoint.checkpoint_id,
                    "metadata": checkpoint.recovery_metadata,
                },
            )
        )
        return checkpoint


def _risk_for_action(action_type: str) -> ActionRiskLevel:
    mapping = {
        "conversation.respond": ActionRiskLevel.SAFE,
        "system.action_refused": ActionRiskLevel.SAFE,
        "process.inspect": ActionRiskLevel.SAFE,
        "filesystem.read": ActionRiskLevel.SAFE,
        "filesystem.list": ActionRiskLevel.SAFE,
        "application.launch": ActionRiskLevel.WARNING,
    }
    return mapping.get(action_type, ActionRiskLevel.CRITICAL)
