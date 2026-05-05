from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecoveryExplanation:
    explanation: str
    likely_reason: str
    safe_next_steps: tuple[str, ...]
    related_safe_commands: tuple[str, ...]


class RecoveryExplanationService:
    """Maps common local failures to deterministic assistant-quality explanations."""

    def explain(
        self,
        *,
        operation_type: str,
        original_request: str | None,
        failure_message: str,
        context: dict[str, object] | None = None,
    ) -> RecoveryExplanation:
        normalized_type = operation_type.strip().lower()
        normalized_message = " ".join(failure_message.strip().split())
        context = context or {}

        if normalized_type == "app_unavailable":
            app_name = str(context.get("app_name") or "that app")
            command_name = str(context.get("command_name") or app_name)
            return RecoveryExplanation(
                explanation=f"I understood this as {app_name}, but I could not launch it using the configured command.",
                likely_reason=f"{app_name} is not installed, or the `{command_name}` command is not available in PATH.",
                safe_next_steps=(
                    f"Open {app_name} manually if it is installed.",
                    f"Add the `{command_name}` command to PATH.",
                    "Update LEO's app allowlist later with a safe installed path.",
                ),
                related_safe_commands=(),
            )

        if normalized_type == "no_pending_workflow_preview":
            return RecoveryExplanation(
                explanation="There is no workflow waiting for confirmation.",
                likely_reason="A workflow preview has not been created in this session, or it was already confirmed or cancelled.",
                safe_next_steps=("Preview a workflow first.",),
                related_safe_commands=("/workflow preview <workflow_id>",),
            )

        if normalized_type == "no_current_project":
            return RecoveryExplanation(
                explanation="LEO does not currently know which project to use.",
                likely_reason="No current project workspace has been selected yet.",
                safe_next_steps=("Set the current project before retrying the command.",),
                related_safe_commands=("/project set <name> <path>", "/project list"),
            )

        if normalized_type == "unknown_id":
            noun = str(context.get("noun") or "saved item")
            list_command = str(context.get("list_command") or "/check all")
            return RecoveryExplanation(
                explanation="That ID does not match a saved item.",
                likely_reason=f"The requested {noun} does not exist, or the ID was copied incorrectly.",
                safe_next_steps=("List available items first and retry with a valid ID.",),
                related_safe_commands=(list_command,),
            )

        if normalized_type == "empty_response":
            return RecoveryExplanation(
                explanation="I could not map that request to a local capability or provider response.",
                likely_reason="The request was ambiguous, or no local handler or provider response was produced.",
                safe_next_steps=(
                    "Try a clearer command.",
                    "Review the current safe state and suggestions.",
                ),
                related_safe_commands=("/check all", "/suggest"),
            )

        return RecoveryExplanation(
            explanation=normalized_message or "The operation failed.",
            likely_reason="LEO could not classify this failure precisely.",
            safe_next_steps=("Retry with a clearer command.",),
            related_safe_commands=("/check all",),
        )
