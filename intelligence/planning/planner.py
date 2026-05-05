from __future__ import annotations

from time import perf_counter
from typing import TYPE_CHECKING

from core.events import Event, EventBus
from core.shared.enums import EventType
from intelligence.planning.plan_graph import PlanGraph
from intelligence.reasoning.dependency_resolver import DependencyResolver
from intelligence.reasoning.task_decomposer import TaskDecomposer

if TYPE_CHECKING:
    from core.observability import MetricsRegistry, TraceRecorder
    from intelligence.planning.durable_plan_store import DurablePlanStore
    from memory.core.memory_manager import MemoryManager


class Planner:
    """Deterministic planner that constructs validated plan graphs from structured goals."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        decomposer: TaskDecomposer | None = None,
        resolver: DependencyResolver | None = None,
        metrics_registry: "MetricsRegistry | None" = None,
        trace_recorder: "TraceRecorder | None" = None,
        durable_plan_store: "DurablePlanStore | None" = None,
        memory_manager: "MemoryManager | None" = None,
    ) -> None:
        self._event_bus = event_bus
        self._decomposer = decomposer or TaskDecomposer()
        self._resolver = resolver or DependencyResolver()
        self._metrics_registry = metrics_registry
        self._trace_recorder = trace_recorder
        self._durable_plan_store = durable_plan_store
        self._memory_manager = memory_manager

    def create_plan(self, *, plan_id: str, goal: dict[str, object]) -> PlanGraph:
        started = perf_counter()
        goal_type = str(goal.get("goal_type", "unknown.goal"))
        steps = self._decomposer.decompose(goal)
        graph = PlanGraph.create(plan_id=plan_id, goal_type=goal_type, steps=steps)

        self._resolver.validate(graph)
        order = self._resolver.topological_order(graph)
        graph = PlanGraph.from_dict(
            {
                **graph.to_dict(),
                "metadata": {**graph.metadata, "topological_order": list(order)},
            }
        )

        self._event_bus.dispatch(
            Event.create(
                source="planner",
                event_type=EventType.PLAN_CREATED.value,
                payload={"plan": graph.to_dict()},
            )
        )
        if self._metrics_registry is not None:
            self._metrics_registry.record_timing(
                "planning.duration",
                (perf_counter() - started) * 1000,
                tags=(goal_type,),
            )
            self._metrics_registry.increment_counter("planning.plans_created", tags=(goal_type,))
        if self._trace_recorder is not None:
            self._trace_recorder.record_reasoning_trace(
                {"trace_id": plan_id, "goal": goal, "generated_plan": graph.to_dict()}
            )
        if self._durable_plan_store is not None:
            self._durable_plan_store.persist_plan(graph)
        if self._memory_manager is not None:
            self._memory_manager.persist_durable_plan(graph)
        return graph
