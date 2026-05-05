from types import SimpleNamespace

import pytest

from intelligence.models.lmstudio_provider import LMStudioProvider, LMStudioProviderError


class _FakeModelsAPI:
    def __init__(self, model_ids: list[str] | None = None, error: Exception | None = None) -> None:
        self._model_ids = model_ids or []
        self._error = error

    def list(self):
        if self._error is not None:
            raise self._error
        return SimpleNamespace(data=[SimpleNamespace(id=model_id) for model_id in self._model_ids])


class _FakeChatCompletionsAPI:
    def __init__(self, response_text: str = "hello") -> None:
        self._response_text = response_text

    def create(self, **kwargs):
        _ = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self._response_text),
                )
            ]
        )


class _FakeClient:
    def __init__(self, model_ids: list[str] | None = None, response_text: str = "hello") -> None:
        self.models = _FakeModelsAPI(model_ids=model_ids)
        self.chat = SimpleNamespace(completions=_FakeChatCompletionsAPI(response_text=response_text))


def test_lmstudio_provider_uses_first_listed_model_and_generates_response() -> None:
    provider = LMStudioProvider(client=_FakeClient(model_ids=["local-model", "backup-model"], response_text="Hi there"))

    assert provider.list_models() == ["local-model", "backup-model"]
    assert provider.get_default_model() == "local-model"
    assert provider.generate_response([{"role": "user", "content": "hello"}]) == "Hi there"


def test_lmstudio_provider_falls_back_to_configured_model_when_listing_fails() -> None:
    failing_client = SimpleNamespace(
        models=_FakeModelsAPI(error=RuntimeError("offline")),
        chat=SimpleNamespace(completions=_FakeChatCompletionsAPI(response_text="Fallback works")),
    )
    provider = LMStudioProvider(client=failing_client, fallback_model="fallback-model")

    assert provider.get_default_model() == "fallback-model"


def test_lmstudio_provider_raises_clear_error_when_no_model_loaded() -> None:
    provider = LMStudioProvider(client=_FakeClient(model_ids=[]))

    with pytest.raises(LMStudioProviderError, match="no model is loaded"):
        provider.list_models()
