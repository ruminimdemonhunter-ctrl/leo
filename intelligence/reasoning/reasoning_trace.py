from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import REASONING_TRACE_SCHEMA_VERSION
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class ReasoningTrace:
    trace_id: str
    goal: JSONDict
    generated_plan: JSONDict
    step_transitions: tuple[JSONDict, ...]
    failures: tuple[JSONDict, ...]
    retries: tuple[JSONDict, ...]
    verification_outcomes: tuple[JSONDict, ...]
    created_at: datetime
    schema_version: str = REASONING_TRACE_SCHEMA_VERSION
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(cls, *, goal: JSONDict, generated_plan: JSONDict, metadata: JSONDict | None = None) -> "ReasoningTrace":
        return cls(
            trace_id=str(uuid4()),
            goal=goal,
            generated_plan=generated_plan,
            step_transitions=(),
            failures=(),
            retries=(),
            verification_outcomes=(),
            created_at=datetime.now(UTC),
            metadata=metadata or {},
        )

    def with_step_transition(self, transition: JSONDict) -> "ReasoningTrace":
        return ReasoningTrace(
            trace_id=self.trace_id,
            goal=self.goal,
            generated_plan=self.generated_plan,
            step_transitions=self.step_transitions + (transition,),
            failures=self.failures,
            retries=self.retries,
            verification_outcomes=self.verification_outcomes,
            created_at=self.created_at,
            schema_version=self.schema_version,
            metadata=self.metadata,
        )

    def with_failure(self, failure: JSONDict) -> "ReasoningTrace":
        return ReasoningTrace(
            trace_id=self.trace_id,
            goal=self.goal,
            generated_plan=self.generated_plan,
            step_transitions=self.step_transitions,
            failures=self.failures + (failure,),
            retries=self.retries,
            verification_outcomes=self.verification_outcomes,
            created_at=self.created_at,
            schema_version=self.schema_version,
            metadata=self.metadata,
        )

    def with_retry(self, retry: JSONDict) -> "ReasoningTrace":
        return ReasoningTrace(
            trace_id=self.trace_id,
            goal=self.goal,
            generated_plan=self.generated_plan,
            step_transitions=self.step_transitions,
            failures=self.failures,
            retries=self.retries + (retry,),
            verification_outcomes=self.verification_outcomes,
            created_at=self.created_at,
            schema_version=self.schema_version,
            metadata=self.metadata,
        )

    def with_verification(self, verification: JSONDict) -> "ReasoningTrace":
        return ReasoningTrace(
            trace_id=self.trace_id,
            goal=self.goal,
            generated_plan=self.generated_plan,
            step_transitions=self.step_transitions,
            failures=self.failures,
            retries=self.retries,
            verification_outcomes=self.verification_outcomes + (verification,),
            created_at=self.created_at,
            schema_version=self.schema_version,
            metadata=self.metadata,
        )

    def to_dict(self) -> JSONDict:
        return {
            "trace_id": self.trace_id,
            "goal": self.goal,
            "generated_plan": self.generated_plan,
            "step_transitions": list(self.step_transitions),
            "failures": list(self.failures),
            "retries": list(self.retries),
            "verification_outcomes": list(self.verification_outcomes),
            "created_at": self.created_at.isoformat(),
            "schema_version": self.schema_version,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ReasoningTrace":
        return cls(
            trace_id=str(data["trace_id"]),
            goal=dict(data.get("goal", {})),
            generated_plan=dict(data.get("generated_plan", {})),
            step_transitions=tuple(dict(item) for item in data.get("step_transitions", [])),
            failures=tuple(dict(item) for item in data.get("failures", [])),
            retries=tuple(dict(item) for item in data.get("retries", [])),
            verification_outcomes=tuple(dict(item) for item in data.get("verification_outcomes", [])),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            schema_version=str(data.get("schema_version", REASONING_TRACE_SCHEMA_VERSION)),
            metadata=dict(data.get("metadata", {})),
        )
