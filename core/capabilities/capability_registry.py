from __future__ import annotations

from core.capabilities.capability_contract import CapabilityContract


class CapabilityRegistry:
    """In-memory capability descriptor registry for future dynamic discovery."""

    def __init__(self) -> None:
        self._capabilities: dict[str, CapabilityContract] = {}

    def register(self, capability: CapabilityContract) -> None:
        if capability.capability_id in self._capabilities:
            raise ValueError(f"Capability already registered: {capability.capability_id}")
        self._capabilities[capability.capability_id] = capability

    def get(self, capability_id: str) -> CapabilityContract | None:
        return self._capabilities.get(capability_id)

    def list(self) -> tuple[CapabilityContract, ...]:
        return tuple(self._capabilities.values())
