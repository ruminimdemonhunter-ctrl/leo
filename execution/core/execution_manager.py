from __future__ import annotations

from time import perf_counter
from typing import TYPE_CHECKING

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from execution.adapters.application_adapter import ApplicationAdapter
from execution.adapters.conversation_adapter import ConversationAdapter, ConversationAdapterError
from execution.adapters.filesystem_adapter import FilesystemAdapter
from execution.adapters.process_adapter import ProcessAdapter
from execution.adapters.refusal_adapter import RefusalAdapter
from execution.core.action_request import ActionRequest
from execution.core.execution_policy import ExecutionPolicy
from execution.core.execution_result import ExecutionResult
from execution.core.safety_validator import SafetyValidator
from execution.core.verification_engine import VerificationEngine

if TYPE_CHECKING:
    from core.observability import MetricsRegistry, RuntimeMetrics, TraceRecorder


class ExecutionManager:
    """Coordinates safe execution request handling without any planning behavior."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        policy: ExecutionPolicy | None = None,
        validator: SafetyValidator | None = None,
        verification_engine: VerificationEngine | None = None,
        adapters_enabled: dict[str, bool] | None = None,
        metrics_registry: "MetricsRegistry | None" = None,
        trace_recorder: "TraceRecorder | None" = None,
        runtime_metrics: "RuntimeMetrics | None" = None,
        conversation_adapter: ConversationAdapter | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._policy = policy or ExecutionPolicy()
        self._validator = validator or SafetyValidator(self._policy)
        self._verification_engine = verification_engine or VerificationEngine()
        self._metrics_registry = metrics_registry
        self._trace_recorder = trace_recorder
        self._runtime_metrics = runtime_metrics

        enabled = adapters_enabled or {}
        self._application_adapter = ApplicationAdapter(enabled=bool(enabled.get("application_adapter", True)))
        self._process_adapter = ProcessAdapter(enabled=bool(enabled.get("process_adapter", True)))
        self._filesystem_adapter = FilesystemAdapter(enabled=bool(enabled.get("filesystem_adapter", True)))
        self._conversation_adapter = conversation_adapter or ConversationAdapter(
            enabled=bool(enabled.get("conversation_adapter", True))
        )
        self._refusal_adapter = RefusalAdapter()

    def execute(self, action: ActionRequest) -> ExecutionResult:
        if self._metrics_registry is not None:
            self._metrics_registry.increment_counter("execution.requested", tags=(action.action_type,))
        self._dispatch(EventType.ACTION_REQUESTED.value, {"action": action.to_dict()})

        validation = self._validator.validate(action)
        self._dispatch(
            EventType.ACTION_VALIDATED.value,
            {
                "action_id": action.action_id,
                "validation": validation.to_dict(),
            },
        )

        if not validation.allowed or validation.requires_confirmation:
            reason = validation.blocked_reason
            if validation.allowed and validation.requires_confirmation:
                reason = "Action requires explicit confirmation"
            blocked_result = ExecutionResult.create(
                action_id=action.action_id,
                success=False,
                execution_time_ms=0,
                error=reason,
                metadata={"blocked": True, "risk_level": validation.risk_level.value},
            )
            self._dispatch(EventType.ACTION_BLOCKED.value, {"result": blocked_result.to_dict()})
            verified = self._verification_engine.verify(blocked_result)
            self._dispatch(EventType.ACTION_VERIFIED.value, {"result": verified.to_dict()})
            self._record_execution_observation(action, verified)
            return verified

        started = perf_counter()
        try:
            output = self._execute_with_adapter(action)
            elapsed_ms = int((perf_counter() - started) * 1000)
            executed = ExecutionResult.create(
                action_id=action.action_id,
                success=True,
                execution_time_ms=elapsed_ms,
                output=output,
                metadata={"blocked": False, "risk_level": validation.risk_level.value},
            )
        except Exception as error:  # pragma: no cover - defensive path
            elapsed_ms = int((perf_counter() - started) * 1000)
            metadata = {"blocked": False, "risk_level": validation.risk_level.value}
            metadata.update(_error_metadata(error))
            executed = ExecutionResult.create(
                action_id=action.action_id,
                success=False,
                execution_time_ms=elapsed_ms,
                error=str(error),
                metadata=metadata,
            )

        self._dispatch(EventType.ACTION_EXECUTED.value, {"result": executed.to_dict()})
        verified = self._verification_engine.verify(executed)
        self._dispatch(EventType.ACTION_VERIFIED.value, {"result": verified.to_dict()})
        self._record_execution_observation(action, verified)
        return verified

    def _execute_with_adapter(self, action: ActionRequest) -> JSONDict:
        if action.action_type.startswith("application."):
            return self._application_adapter.execute(action.action_type, action.target, action.parameters)
        if action.action_type.startswith("process."):
            return self._process_adapter.execute(action.action_type, action.target, action.parameters)
        if action.action_type.startswith("filesystem."):
            return self._filesystem_adapter.execute(action.action_type, action.target, action.parameters)
        if action.action_type == "conversation.respond":
            return self._conversation_adapter.execute(action)
        if action.action_type == "system.action_refused":
            return self._refusal_adapter.execute(action)

        raise ValueError(f"No adapter for action type: {action.action_type}")

    def _dispatch(self, event_type: str, payload: JSONDict) -> None:
        event = Event.create(
            source="execution.manager",
            event_type=event_type,
            payload=payload,
        )
        self._event_bus.dispatch(event)

    def get_status_provider(self):
        return self._conversation_adapter.get_status_provider()

    def _record_execution_observation(self, action: ActionRequest, result: ExecutionResult) -> None:
        if self._runtime_metrics is not None:
            self._runtime_metrics.record_execution_timing(
                action_type=action.action_type,
                execution_time_ms=result.execution_time_ms,
                success=result.success,
            )
        elif self._metrics_registry is not None:
            self._metrics_registry.record_timing(
                "execution.duration",
                float(result.execution_time_ms),
                tags=(action.action_type, "success" if result.success else "failure"),
            )

        if self._metrics_registry is not None and not result.success:
            self._metrics_registry.increment_counter("execution.failed", tags=(action.action_type,))

        if self._trace_recorder is not None:
            self._trace_recorder.record_execution(
                action_id=action.action_id,
                execution_id=result.execution_id,
                success=result.success,
                duration_ms=float(result.execution_time_ms),
            )


def _error_metadata(error: Exception) -> JSONDict:
    if isinstance(error, ConversationAdapterError):
        metadata: JSONDict = {}
        if error.provider:
            metadata["provider"] = error.provider
        if error.model:
            metadata["model"] = error.model
        return metadata
    return {}
