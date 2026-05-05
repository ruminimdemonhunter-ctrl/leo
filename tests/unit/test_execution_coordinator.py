from execution.core.execution_result import ExecutionResult, VerificationStatus
from intelligence.planning.execution_coordinator import ExecutionCoordinator
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep
from intelligence.reasoning.reasoning_trace import ReasoningTrace
from core.events import EventBus


class _FakeExecutionManager:
    def __init__(self, results: list[ExecutionResult]) -> None:
        self._results = results
        self.requests = []

    def execute(self, action_request):
        self.requests.append(action_request)
        return self._results.pop(0)


def test_execution_coordinator_runs_steps_in_order() -> None:
    bus = EventBus()
    step = PlanStep.create(step_id="s1", action_type="process.inspect", target="system")
    plan = PlanGraph.create(plan_id="p1", goal_type="process.inspect", steps=(step,))

    result = ExecutionResult.create(
        action_id="a1",
        success=True,
        execution_time_ms=1,
        verification_status=VerificationStatus.PASSED,
    )
    manager = _FakeExecutionManager([result])
    coordinator = ExecutionCoordinator(bus, manager)
    trace = ReasoningTrace.create(goal={"goal_type": "process.inspect"}, generated_plan=plan.to_dict())

    executed_plan, results, updated_trace, actions = coordinator.run(plan, trace=trace, source_task_id="t1")

    assert len(results) == 1
    assert len(actions) == 1
    assert manager.requests[0].source_task_id == "t1"
    assert executed_plan.step_by_id("s1").status.value == "completed"
    assert len(updated_trace.step_transitions) >= 1
