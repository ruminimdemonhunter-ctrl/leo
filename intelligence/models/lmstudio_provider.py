from __future__ import annotations

import os

from intelligence.models.base_provider import BaseProvider

try:
    from openai import OpenAI
    from openai import OpenAIError
except ImportError:  # pragma: no cover - depends on environment packaging
    OpenAI = None

    class OpenAIError(Exception):
        """Fallback error type when openai is unavailable."""


class LMStudioProviderError(RuntimeError):
    """Raised when LM Studio is unavailable or misconfigured."""


class LMStudioProvider(BaseProvider):
    """OpenAI-compatible LM Studio chat provider."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        fallback_model: str | None = None,
        timeout: float | None = None,
        client: OpenAI | None = None,
    ) -> None:
        self._base_url = base_url or os.getenv("LEO_LMSTUDIO_BASE_URL", "http://localhost:1234/v1")
        self._api_key = api_key or os.getenv("LEO_LMSTUDIO_API_KEY", "lm-studio")
        self._fallback_model = fallback_model or os.getenv("LEO_LMSTUDIO_MODEL") or None
        self._timeout = float(timeout or os.getenv("LEO_LMSTUDIO_TIMEOUT", "60"))
        self._resolved_model: str | None = self._fallback_model

        if client is not None:
            self._client = client
            return

        if OpenAI is None:
            raise LMStudioProviderError(
                "The openai package is not installed. Install dependencies before starting LEO."
            )

        self._client = OpenAI(
            base_url=self._base_url,
            api_key=self._api_key,
            timeout=self._timeout,
        )

    def provider_name(self) -> str:
        return "lmstudio"

    def base_url(self) -> str:
        return self._base_url

    def current_model(self) -> str | None:
        return self._resolved_model

    def list_models(self) -> list[str]:
        try:
            models = self._client.models.list()
        except OpenAIError as error:
            raise LMStudioProviderError(
                "LEO could not reach LM Studio. Start LM Studio server and load a model."
            ) from error
        except Exception as error:  # pragma: no cover - defensive path
            raise LMStudioProviderError(
                "LEO could not reach LM Studio. Start LM Studio server and load a model."
            ) from error

        model_ids = [str(model.id) for model in getattr(models, "data", []) if getattr(model, "id", None)]
        if not model_ids:
            raise LMStudioProviderError("LEO found LM Studio, but no model is loaded.")
        return model_ids

    def get_default_model(self) -> str:
        try:
            models = self.list_models()
        except LMStudioProviderError:
            if self._fallback_model:
                self._resolved_model = self._fallback_model
                return self._fallback_model
            raise

        if models:
            self._resolved_model = models[0]
            return models[0]
        if self._fallback_model:
            self._resolved_model = self._fallback_model
            return self._fallback_model
        raise LMStudioProviderError("LEO found LM Studio, but no model is loaded.")

    def generate_response(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 800,
    ) -> str:
        model = self.get_default_model()
        try:
            response = self._client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except OpenAIError as error:
            raise LMStudioProviderError(
                "LEO could not reach LM Studio. Start LM Studio server and load a model."
            ) from error
        except Exception as error:  # pragma: no cover - defensive path
            raise LMStudioProviderError(
                "LEO could not reach LM Studio. Start LM Studio server and load a model."
            ) from error

        choices = getattr(response, "choices", [])
        if not choices:
            raise LMStudioProviderError("LEO received an empty response from LM Studio.")

        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if isinstance(content, str) and content.strip():
            return content.strip()
        raise LMStudioProviderError("LEO received an empty response from LM Studio.")
