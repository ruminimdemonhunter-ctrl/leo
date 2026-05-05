from perception.text.goal_mapper import GoalMapper
from perception.text.intent_models import Intent


def test_goal_mapper_preserves_prompt_for_conversation_requests() -> None:
    goal = GoalMapper().map_intent(
        Intent.create(
            intent_type="conversational.general",
            confidence=0.8,
            entities=(),
            raw_input="hello there",
            normalized_input="hello there",
        )
    )

    assert goal["goal_type"] == "conversation.response"
    assert goal["prompt"] == "hello there"


def test_goal_mapper_routes_action_request_to_refusal_goal() -> None:
    goal = GoalMapper().map_intent(
        Intent.create(
            intent_type="application.launch",
            confidence=0.8,
            entities=(),
            raw_input="open Chrome",
            normalized_input="open chrome",
        )
    )

    assert goal["goal_type"] == "system.action_refused"
    assert goal["prompt"] == "open Chrome"
    assert goal["boundary_category"] == "application_control"
