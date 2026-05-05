import pytest

from core.capabilities import CapabilityContract, CapabilityRegistry
from core.shared.enums import SafetyLevel


def test_capability_registry_registers_and_reads_capability() -> None:
    registry = CapabilityRegistry()
    capability = CapabilityContract(
        capability_id="memory.lookup",
        name="Memory Lookup",
        description="Read memory by key",
        input_schema={"type": "object", "required": ["key"]},
        output_schema={"type": "object", "properties": {"value": {"type": "string"}}},
        safety_level=SafetyLevel.SAFE,
    )

    registry.register(capability)

    assert registry.get("memory.lookup") == capability
    assert registry.list() == (capability,)


def test_capability_registry_rejects_duplicate_ids() -> None:
    registry = CapabilityRegistry()
    capability = CapabilityContract(
        capability_id="execution.run",
        name="Execution Run",
        description="Run execution adapter action",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        safety_level=SafetyLevel.RESTRICTED,
    )

    registry.register(capability)

    with pytest.raises(ValueError):
        registry.register(capability)
