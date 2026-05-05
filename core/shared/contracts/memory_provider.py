from abc import ABC, abstractmethod

from core.shared.types import JSONValue


class MemoryProvider(ABC):
    @abstractmethod
    def get(self, key: str) -> JSONValue | None:
        """Read a value from memory by key."""

    @abstractmethod
    def put(self, key: str, value: JSONValue) -> None:
        """Persist a value in memory."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete a value by key."""
