import pytest

from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep
from intelligence.reasoning.dependency_resolver import DependencyResolver


def test_dependency_resolver_topological_order() -> None:
    a = PlanStep.create(step_id="a", action_type="process.inspect", target="system")
    b = PlanStep.create(step_id="b", action_type="filesystem.list", target=".", dependencies=("a",))
    graph = PlanGraph.create(plan_id="p1", goal_type="system.performance.analysis", steps=(a, b))

    order = DependencyResolver().topological_order(graph)

    assert order == ("a", "b")


def test_dependency_resolver_detects_circular_dependency() -> None:
    a = PlanStep.create(step_id="a", action_type="process.inspect", target="system", dependencies=("b",))
    b = PlanStep.create(step_id="b", action_type="filesystem.list", target=".", dependencies=("a",))
    graph = PlanGraph.create(plan_id="p2", goal_type="x", steps=(a, b))

    with pytest.raises(ValueError):
        DependencyResolver().topological_order(graph)
