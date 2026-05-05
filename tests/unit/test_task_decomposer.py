from intelligence.reasoning.task_decomposer import TaskDecomposer


def test_task_decomposer_deterministic_mapping() -> None:
    decomposer = TaskDecomposer()

    steps = decomposer.decompose({"goal_type": "system.performance.analysis"})

    assert len(steps) == 2
    assert steps[0].action_type == "process.inspect"
    assert steps[1].dependencies == (steps[0].step_id,)


def test_task_decomposer_creates_conversation_step_for_general_text() -> None:
    decomposer = TaskDecomposer()

    steps = decomposer.decompose(
        {
            "goal_type": "conversation.response",
            "target": "explain RAM in simple words",
        }
    )

    assert len(steps) == 1
    assert steps[0].action_type == "conversation.respond"
    assert steps[0].target == "explain RAM in simple words"


def test_task_decomposer_creates_conversation_step_for_unknown_goal() -> None:
    decomposer = TaskDecomposer()

    steps = decomposer.decompose(
        {
            "goal_type": "unknown.goal",
            "prompt": "hello",
        }
    )

    assert len(steps) == 1
    assert steps[0].action_type == "conversation.respond"
    assert steps[0].target == "hello"


def test_task_decomposer_creates_refusal_step_for_boundary_goal() -> None:
    decomposer = TaskDecomposer()

    steps = decomposer.decompose(
        {
            "goal_type": "system.action_refused",
            "prompt": "open Chrome",
            "session_id": "s1",
            "source": "interface.cli",
            "boundary_category": "application_control",
        }
    )

    assert len(steps) == 1
    assert steps[0].action_type == "system.action_refused"
    assert steps[0].parameters["session_id"] == "s1"
    assert steps[0].parameters["boundary_category"] == "application_control"
