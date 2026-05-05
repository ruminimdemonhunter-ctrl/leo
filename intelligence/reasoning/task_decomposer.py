from __future__ import annotations

from intelligence.planning.plan_step import PlanStep


class TaskDecomposer:
    """Deterministic goal-to-plan-step decomposition without autonomous inference."""

    def decompose(self, goal: dict[str, object]) -> tuple[PlanStep, ...]:
        goal_type = str(goal.get("goal_type", ""))

        if goal_type == "system.action_refused":
            target = str(goal.get("prompt", "") or goal.get("target", "") or "")
            return (
                PlanStep.create(
                    step_id="step.system.action_refused",
                    action_type="system.action_refused",
                    target=target,
                    parameters=_conversation_parameters(goal, target),
                    verification_requirements=("verification_status",),
                    tags=("safety", "refusal"),
                ),
            )

        if goal_type in {
            "",
            "conversation",
            "conversation.response",
            "conversational.general",
            "chat",
            "question",
            "unknown.goal",
            "unknown.safe_text",
        }:
            target = str(goal.get("prompt", "") or goal.get("target", "") or "")
            return (
                PlanStep.create(
                    step_id="step.conversation.respond",
                    action_type="conversation.respond",
                    target=target,
                    parameters=_conversation_parameters(goal, target),
                    verification_requirements=("verification_status",),
                    tags=("conversation",),
                ),
            )

        if goal_type == "system.performance.analysis":
            inspect = PlanStep.create(
                step_id="step.process.inspect",
                action_type="process.inspect",
                target="system",
                parameters={"limit": 5},
                verification_requirements=("verification_status",),
                tags=("diagnostic",),
            )
            list_root = PlanStep.create(
                step_id="step.filesystem.list",
                action_type="filesystem.list",
                target=".",
                parameters={"limit": 20},
                dependencies=(inspect.step_id,),
                verification_requirements=("verification_status",),
                tags=("context",),
            )
            return (inspect, list_root)

        if goal_type in {"application.launch", "application.launch.intent"}:
            return (
                PlanStep.create(
                    step_id="step.application.launch",
                    action_type="application.launch",
                    target=str(goal.get("target", "")),
                    parameters={},
                    verification_requirements=("verification_status",),
                    tags=("launch",),
                ),
            )

        if goal_type in {"process.inspect", "system.status.summary"}:
            return (
                PlanStep.create(
                    step_id="step.process.inspect",
                    action_type="process.inspect",
                    target="system",
                    parameters={"limit": 5},
                    verification_requirements=("verification_status",),
                    tags=("inspection",),
                ),
            )

        if goal_type in {"filesystem.read", "file.search.context"}:
            target = str(goal.get("target", "."))
            action_type = "filesystem.read" if goal_type == "filesystem.read" else "filesystem.list"
            parameters = {"max_bytes": 4096} if action_type == "filesystem.read" else {"limit": 20}
            return (
                PlanStep.create(
                    step_id=f"step.{action_type}",
                    action_type=action_type,
                    target=target,
                    parameters=parameters,
                    verification_requirements=("verification_status",),
                    tags=("filesystem",),
                ),
            )
        target = str(goal.get("prompt", "") or goal.get("target", "") or "")
        if target:
            return (
                PlanStep.create(
                    step_id="step.conversation.respond",
                    action_type="conversation.respond",
                    target=target,
                    parameters=_conversation_parameters(goal, target),
                    verification_requirements=("verification_status",),
                    tags=("conversation",),
                ),
            )
        return ()


def _conversation_parameters(goal: dict[str, object], target: str) -> dict[str, object]:
    parameters: dict[str, object] = {"prompt": target}
    session_id = goal.get("session_id")
    source = goal.get("source")
    user_message = goal.get("user_message") or target
    if session_id is not None:
        parameters["session_id"] = str(session_id)
    if source is not None:
        parameters["source"] = str(source)
    if user_message:
        parameters["user_message"] = str(user_message)
    for key in ("boundary_category", "boundary_reason", "boundary_confidence"):
        if key in goal:
            parameters[key] = goal[key]
    return parameters
