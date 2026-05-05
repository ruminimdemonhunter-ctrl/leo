from pathlib import Path

from execution.safety.app_allowlist import AppAllowlist


def test_allowlist_loads_valid_config(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "apps.yaml"
    config_path.write_text(
        "apps:\n"
        "  chrome:\n"
        "    aliases:\n"
        "      - google chrome\n"
        "    windows:\n"
        "      command: chrome\n",
        encoding="utf-8",
    )

    allowlist = AppAllowlist.load(str(config_path))

    resolved = allowlist.resolve("google chrome", platform_name="windows")
    assert resolved is not None
    assert resolved.name == "chrome"
    assert resolved.command == "chrome"


def test_allowlist_supports_exact_aliases_and_normalization(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "apps.yaml"
    config_path.write_text(
        "apps:\n"
        "  vscode:\n"
        "    aliases:\n"
        "      - editor\n"
        "      - vs code\n"
        "    windows:\n"
        "      command: code\n",
        encoding="utf-8",
    )

    allowlist = AppAllowlist.load(str(config_path))

    resolved = allowlist.resolve("  VS   CODE  ", platform_name="windows")
    assert resolved is not None
    assert resolved.name == "vscode"
    assert resolved.command == "code"


def test_allowlist_reports_ambiguous_alias(sandbox_tmp_path: Path) -> None:
    config_path = sandbox_tmp_path / "apps.yaml"
    config_path.write_text(
        "apps:\n"
        "  chrome:\n"
        "    aliases:\n"
        "      - browser\n"
        "    windows:\n"
        "      command: chrome\n"
        "  firefox:\n"
        "    aliases:\n"
        "      - browser\n"
        "    windows:\n"
        "      command: firefox\n",
        encoding="utf-8",
    )

    allowlist = AppAllowlist.load(str(config_path))

    resolution = allowlist.resolve_match("browser", platform_name="windows")
    assert resolution.resolved_app is None
    assert resolution.ambiguous is True


def test_missing_allowlist_uses_empty_safe_fallback(sandbox_tmp_path: Path) -> None:
    allowlist = AppAllowlist.load(str(sandbox_tmp_path / "missing.yaml"))

    assert allowlist.resolve("chrome", platform_name="windows") is None
