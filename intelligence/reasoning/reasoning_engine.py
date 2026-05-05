from __future__ import annotations

from typing import TYPE_CHECKING

from core.events import Event, EventBus
from core.shared.enums import EventType
from execution.core import ActionRequest
from execution.core import ExecutionManager, ExecutionResult
from intelligence.planning.execution_coordinator import ExecutionCoordinator
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.planner import Planner
from intelligence.reasoning.reasoning_trace import ReasoningTrace

if TYPE_CHECKING:
    from core.observability import MetricsRegistry, RuntimeMetrics, TraceRecorder
    from intelligence.planning.durable_plan_store import DurablePlanStore
    from memory.core.memory_manager import MemoryManager


class ReasoningEngine:
    """Coordinates deterministic planning and execution while emitting auditable traces."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        planner: Planner | None = None,
        execution_coordinator: ExecutionCoordinator | None = None,
        execution_manager: ExecutionManager | None = None,
        metrics_registry: "MetricsRegistry | None" = None,
        trace_recorder: "TraceRecorder | None" = None,
        runtime_metrics: "RuntimeMetrics | None" = None,
        durable_plan_store: "DurablePlanStore | None" = None,
        memory_manager: "MemoryManager | None" = None,
    ) -> None:
        self._event_bus = event_bus
        self._metrics_registry = metrics_registry
        self._trace_recorder = trace_recorder
        self._runtime_metrics = runtime_metrics
        self._planner = planner or Planner(
            event_bus,
            metrics_registry=metrics_registry,
            trace_recorder=trace_recorder,
            durable_plan_store=durable_plan_store,
            memory_manager=memory_manager,
        )
        manager = execution_manager or ExecutionManager(
            event_bus,
            metrics_registry=metrics_registry,
            trace_recorder=trace_recorder,
            runtime_metrics=runtime_metrics,
        )
        self._execution_coordinator = execution_coordinator or ExecutionCoordinator(
            event_bus,
            manager,
            durable_plan_store=durable_plan_store,
            memory_manager=memory_manager,
        )

    def process_goal(
        self,
        *,
        plan_id: str,
        goal: dict[str, object],
        source_task_id: str | None = None,
    ) -> tuple[PlanGraph, tuple[ExecutionResult, ...], ReasoningTrace, tuple[ActionRequest, ...]]:
        plan = self._planner.create_plan(plan_id=plan_id, goal=goal)
        trace = ReasoningTrace.create(goal=goal, generated_plan=plan.to_dict())

        executed_plan, results, trace, actions = self._execution_coordinator.run(
            plan,
            trace=trace,
            source_task_id=source_task_id,
        )

        self._event_bus.dispatch(
            Event.create(
                source="reasoning.engine",
                event_type=EventType.REASONING_TRACE_CREATED.value,
                payload={"trace": trace.to_dict()},
            )
        )
        if self._trace_recorder is not None:
            self._trace_recorder.record_reasoning_trace(trace)
        if self._metrics_registry is not None:
            self._metrics_registry.increment_counter("reasoning.traces_created")
        return executed_plan, results, trace, actions
