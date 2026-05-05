from pathlib import Path

from core.events import EventBus
from core.runtime import runtime_status as runtime_status_module
from core.runtime.runtime_status import RuntimeStatusService
from core.shared.assistant_identity import AssistantIdentity
from memory.core import MemoryManager


class _StatusProvider:
    def __init__(self) -> None:
        self.default_model_calls = 0

    def get_default_model(self) -> str:
        self.default_model_calls += 1
        return "qwen2.5-7b-instruct"

    def base_url(self) -> str:
        return "http://localhost:1234/v1"


def test_runtime_status_service_collects_expected_fields(sandbox_tmp_path: Path) -> None:
    identity = AssistantIdentity(
        name="LEO",
        role="local-first personal operating assistant",
        mode="conversation_only",
        system_prompt="Configured prompt.",
        source_path="configs/assistant_identity.yaml",
        fallback_used=False,
    )
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    provider = _StatusProvider()
    service = RuntimeStatusService(
        assistant_identity=identity,
        memory_manager=memory_manager,
        provider=provider,
    )

    status = service.collect("session-1")

    assert status.mode == "conversation_only"
    assert status.assistant_name == "LEO"
    assert status.identity_config_path == "configs/assistant_identity.yaml"
    assert status.identity_fallback_used is False
    assert status.safe_intent_boundary_enabled is True
    assert status.lmstudio_reachable is True
    assert status.lmstudio_model == "qwen2.5-7b-instruct"
    assert status.provider_base_url == "http://localhost:1234/v1"
    assert status.memory_available is True
    assert status.context_limit == 10


def test_runtime_status_service_handles_missing_provider_dependency(monkeypatch, sandbox_tmp_path: Path) -> None:
    identity = AssistantIdentity(
        name="LEO",
        role="local-first personal operating assistant",
        mode="conversation_only",
        system_prompt="Configured prompt.",
        source_path="configs/assistant_identity.yaml",
        fallback_used=False,
    )
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")

    def _raise_provider_error():
        raise RuntimeError("openai missing")

    monkeypatch.setattr(runtime_status_module, "LMStudioProvider", _raise_provider_error)
    service = RuntimeStatusService(
        assistant_identity=identity,
        memory_manager=memory_manager,
    )

    status = service.collect("session-1")

    assert status.lmstudio_reachable is False
    assert status.lmstudio_model is None
    assert status.provider_base_url == "http://localhost:1234/v1"
