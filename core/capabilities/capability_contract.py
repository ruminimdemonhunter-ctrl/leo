from __future__ import annotations

from dataclasses import dataclass

from core.shared.enums import SafetyLevel
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class CapabilityContract:
    capability_id: str
    name: str
    description: str
    input_schema: JSONDict
    output_schema: JSONDict
    safety_level: SafetyLevel

    def to_dict(self) -> JSONDict:
        return {
            "capability_id": self.capability_id,
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "safety_level": self.safety_level.value,
        }
