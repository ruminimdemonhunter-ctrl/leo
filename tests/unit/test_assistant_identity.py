from pathlib import Path

from core.shared.assistant_identity import AssistantIdentityLoader, DEFAULT_SAFE_SYSTEM_PROMPT


def test_loads_valid_assistant_identity_config(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "assistant_identity.yaml"
    config_path.write_text(
        "name: Test LEO\nrole: test role\nmode: conversation_only\nsystem_prompt: |\n  Custom prompt.\n",
        encoding="utf-8",
    )

    identity = AssistantIdentityLoader().load(str(config_path))

    assert identity.name == "Test LEO"
    assert identity.role == "test role"
    assert identity.mode == "conversation_only"
    assert identity.system_prompt == "Custom prompt."
    assert identity.fallback_used is False


def test_missing_config_uses_fallback(sandbox_tmp_path: Path) -> None:
    identity = AssistantIdentityLoader().load(str(sandbox_tmp_path / "missing.yaml"))

    assert identity.fallback_used is True
    assert identity.system_prompt == DEFAULT_SAFE_SYSTEM_PROMPT


def test_invalid_config_uses_fallback(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "assistant_identity.yaml"
    config_path.write_text("system_prompt: [unterminated", encoding="utf-8")

    identity = AssistantIdentityLoader().load(str(config_path))

    assert identity.fallback_used is True
    assert identity.system_prompt == DEFAULT_SAFE_SYSTEM_PROMPT


def test_empty_system_prompt_uses_fallback(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "assistant_identity.yaml"
    config_path.write_text("name: LEO\nrole: test\nmode: conversation_only\nsystem_prompt: ''\n", encoding="utf-8")

    identity = AssistantIdentityLoader().load(str(config_path))

    assert identity.fallback_used is True
    assert identity.system_prompt == DEFAULT_SAFE_SYSTEM_PROMPT


def test_env_path_override_works(monkeypatch, sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "assistant_identity.yaml"
    config_path.write_text(
        "name: Override LEO\nrole: custom\nmode: conversation_only\nsystem_prompt: |\n  Override prompt.\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LEO_ASSISTANT_IDENTITY_PATH", str(config_path))

    identity = AssistantIdentityLoader().load()

    assert identity.name == "Override LEO"
    assert identity.system_prompt == "Override prompt."
