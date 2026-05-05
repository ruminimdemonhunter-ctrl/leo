from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep


def test_plan_graph_serialization_roundtrip() -> None:
    step = PlanStep.create(
        step_id="s1",
        action_type="process.inspect",
        target="system",
    )
    graph = PlanGraph.create(plan_id="p1", goal_type="process.inspect", steps=(step,))

    restored = PlanGraph.from_dict(graph.to_dict())

    assert restored == graph
