from core.events import EventBus
from core.shared.enums import EventType
from execution.core.execution_result import ExecutionResult
from intelligence.planning.execution_coordinator import ExecutionCoordinator
from intelligence.planning.planner import Planner
from intelligence.reasoning.reasoning_engine import ReasoningEngine


class _SuccessExecutionManager:
    def execute(self, action_request):
        return ExecutionResult.create(action_id=action_request.action_id, success=True, execution_time_ms=1)


def test_reasoning_engine_creates_trace_and_event() -> None:
    bus = EventBus()
    events = []
    bus.register(EventType.REASONING_TRACE_CREATED.value, events.append)

    engine = ReasoningEngine(bus, execution_manager=_SuccessExecutionManager())
    plan, results, trace, actions = engine.process_goal(
        plan_id="p1",
        goal={"goal_type": "process.inspect"},
        source_task_id="t1",
    )

    assert plan.goal_type == "process.inspect"
    assert len(results) == 1
    assert len(actions) == 1
    assert trace.goal["goal_type"] == "process.inspect"
    assert len(events) == 1
