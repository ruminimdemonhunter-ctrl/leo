from abc import ABC, abstractmethod

from core.shared.types import JSONDict


class ModelProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, context: JSONDict | None = None) -> str:
        """Generate a model response for the given prompt."""
