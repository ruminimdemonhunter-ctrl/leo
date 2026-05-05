from __future__ import annotations

from dataclasses import dataclass, replace

from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


@dataclass(frozen=True, slots=True)
class DependencyResolution:
    order: tuple[str, ...]
    blocked_steps: tuple[str, ...]


class DependencyResolver:
    """Validates and resolves deterministic dependency ordering for plan steps."""

    def validate(self, graph: PlanGraph) -> None:
        step_ids = [step.step_id for step in graph.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("Duplicate step ids detected")

        known = set(step_ids)
        for step in graph.steps:
            for dependency in step.dependencies:
                if dependency not in known:
                    raise ValueError(f"Unknown dependency: {dependency} for step {step.step_id}")

        self.topological_order(graph)

    def topological_order(self, graph: PlanGraph) -> tuple[str, ...]:
        adjacency: dict[str, set[str]] = {step.step_id: set() for step in graph.steps}
        indegree: dict[str, int] = {step.step_id: 0 for step in graph.steps}

        for step in graph.steps:
            for dependency in step.dependencies:
                adjacency[dependency].add(step.step_id)
                indegree[step.step_id] += 1

        queue = sorted(step_id for step_id, degree in indegree.items() if degree == 0)
        ordered: list[str] = []

        while queue:
            current = queue.pop(0)
            ordered.append(current)
            for follower in sorted(adjacency[current]):
                indegree[follower] -= 1
                if indegree[follower] == 0:
                    queue.append(follower)
            queue.sort()

        if len(ordered) != len(graph.steps):
            raise ValueError("Circular dependency detected")

        return tuple(ordered)

    def blocked_steps(self, graph: PlanGraph) -> tuple[str, ...]:
        statuses = {step.step_id: step.status for step in graph.steps}
        blocked: list[str] = []

        for step in graph.steps:
            if step.status in {PlanStepStatus.COMPLETED, PlanStepStatus.RUNNING}:
                continue

            if any(statuses.get(dep) in {PlanStepStatus.FAILED, PlanStepStatus.BLOCKED} for dep in step.dependencies):
                blocked.append(step.step_id)

        return tuple(blocked)

    def apply_blocked_status(self, graph: PlanGraph) -> PlanGraph:
        blocked_ids = set(self.blocked_steps(graph))
        updated = graph
        for step in graph.steps:
            if step.step_id in blocked_ids and step.status not in {PlanStepStatus.COMPLETED, PlanStepStatus.BLOCKED}:
                updated = updated.update_step(replace(step, status=PlanStepStatus.BLOCKED))
        return updated
