from execution.core.execution_result import ExecutionResult
from intelligence.planning.execution_coordinator import ExecutionCoordinator
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStep
from intelligence.reasoning.reasoning_trace import ReasoningTrace
from intelligence.reasoning.recovery_manager import RecoveryManager
from core.events import EventBus


class _FlakyExecutionManager:
    def __init__(self) -> None:
        self.calls = 0

    def execute(self, action_request):
        self.calls += 1
        if self.calls == 1:
            return ExecutionResult.create(action_id=action_request.action_id, success=False, execution_time_ms=1, error="fail")
        return ExecutionResult.create(action_id=action_request.action_id, success=True, execution_time_ms=1)


def test_recovery_manager_triggers_retry() -> None:
    bus = EventBus()
    manager = _FlakyExecutionManager()
    recovery = RecoveryManager(bus, max_retries=1)
    coordinator = ExecutionCoordinator(bus, manager, recovery_manager=recovery)

    step = PlanStep.create(step_id="s1", action_type="process.inspect", target="system")
    plan = PlanGraph.create(plan_id="p1", goal_type="process.inspect", steps=(step,))
    trace = ReasoningTrace.create(goal={"goal_type": "process.inspect"}, generated_plan=plan.to_dict())

    executed_plan, results, updated_trace, _ = coordinator.run(plan, trace=trace)

    assert manager.calls == 2
    assert len(results) == 2
    assert executed_plan.step_by_id("s1").status.value == "completed"
    assert len(updated_trace.retries) == 1
