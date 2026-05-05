from core.events import EventBus
from core.shared.enums import EventType
from intelligence.planning.planner import Planner


def test_planner_creates_plan_and_emits_event() -> None:
    bus = EventBus()
    events = []
    bus.register(EventType.PLAN_CREATED.value, events.append)

    planner = Planner(bus)
    plan = planner.create_plan(plan_id="p1", goal={"goal_type": "process.inspect"})

    assert plan.plan_id == "p1"
    assert len(plan.steps) == 1
    assert len(events) == 1


def test_planner_creates_conversation_plan_for_general_text() -> None:
    bus = EventBus()
    planner = Planner(bus)

    plan = planner.create_plan(
        plan_id="conversation-plan",
        goal={"goal_type": "conversation.response", "target": "hello"},
    )

    assert len(plan.steps) == 1
    assert plan.steps[0].action_type == "conversation.respond"
    assert plan.steps[0].target == "hello"
