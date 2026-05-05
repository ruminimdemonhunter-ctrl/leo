import subprocess

from execution.adapters.application_launcher import ApplicationLauncher
from execution.safety.app_allowlist import ResolvedApp


def test_launcher_uses_popen_list_form(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []

    def _fake_popen(args, **kwargs):
        calls.append((args, kwargs))
        class _Proc:
            pass
        return _Proc()

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    launcher = ApplicationLauncher()

    result = launcher.open_app(ResolvedApp(name="chrome", command="chrome", platform="windows"))

    assert result.success is True
    assert calls[0][0] == ["chrome"]
    assert "shell" not in calls[0][1]


def test_launcher_handles_file_not_found_cleanly(monkeypatch) -> None:
    def _raise_not_found(args, **kwargs):
        _ = args
        _ = kwargs
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "Popen", _raise_not_found)
    launcher = ApplicationLauncher()

    result = launcher.open_app(ResolvedApp(name="chrome", command="chrome", platform="windows"))

    assert result.success is False
    assert "not installed or not available" in (result.error or "")
