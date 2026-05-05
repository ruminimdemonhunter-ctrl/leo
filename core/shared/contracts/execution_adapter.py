from abc import ABC, abstractmethod

from core.shared.types import JSONDict


class ExecutionAdapter(ABC):
    @abstractmethod
    def execute(self, action: str, payload: JSONDict | None = None) -> JSONDict:
        """Execute an action and return structured result metadata."""
