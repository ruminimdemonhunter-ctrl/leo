from intelligence.planning.action_planner import ActionPlanner
from perception.system_monitor.system_inspector import ProcessInfo, SystemInspector, SystemResources, SystemStatus


class _PerformanceInspector(SystemInspector):
    def get_status(self) -> SystemStatus:
        return SystemStatus(os="Windows 11", cpu_percent=82.0, memory_percent=78.0, uptime=3600.0)

    def get_resources(self) -> SystemResources:
        return SystemResources(
            cpu_percent=82.0,
            cpu_count=8,
            memory_total=16 * 1024**3,
            memory_used=12 * 1024**3,
            memory_percent=78.0,
            disk_total=512 * 1024**3,
            disk_used=120 * 1024**3,
            disk_percent=23.0,
        )

    def get_processes(self, limit: int = 10) -> list[ProcessInfo]:
        _ = limit
        return [
            ProcessInfo(pid=1, name="chrome.exe", cpu_percent=12.0, memory_percent=8.0),
            ProcessInfo(pid=2, name="python.exe", cpu_percent=5.0, memory_percent=3.0),
        ]


class _MemoryInspector(SystemInspector):
    def get_status(self) -> SystemStatus:
        return SystemStatus(os="Windows 11", cpu_percent=20.0, memory_percent=88.0, uptime=3600.0)

    def get_resources(self) -> SystemResources:
        return SystemResources(
            cpu_percent=20.0,
            cpu_count=8,
            memory_total=16 * 1024**3,
            memory_used=14 * 1024**3,
            memory_percent=88.0,
            disk_total=512 * 1024**3,
            disk_used=120 * 1024**3,
            disk_percent=23.0,
        )

    def get_processes(self, limit: int = 10) -> list[ProcessInfo]:
        _ = limit
        return [ProcessInfo(pid=1, name="chrome.exe", cpu_percent=4.0, memory_percent=22.0)]


class _BrokenInspector(SystemInspector):
    def get_status(self) -> SystemStatus:
        raise RuntimeError("broken")


def test_slow_request_uses_system_metrics() -> None:
    plan = ActionPlanner().plan("my laptop is slow", _PerformanceInspector())

    assert "CPU usage: 82%" in plan.observations
    assert "Memory usage: 78%" in plan.observations
    assert "Top process: chrome.exe" in plan.observations
    assert plan.execution_allowed is False


def test_high_cpu_produces_correct_observation() -> None:
    plan = ActionPlanner().plan("improve performance", _PerformanceInspector())

    assert "CPU usage: 82%" in plan.observations


def test_high_memory_produces_correct_observation() -> None:
    plan = ActionPlanner().plan("reduce memory usage", _MemoryInspector())

    assert "Memory usage: 88%" in plan.observations
    assert "Top memory process: chrome.exe" in plan.observations


def test_unknown_request_produces_safe_plan() -> None:
    plan = ActionPlanner().plan("help with something", _PerformanceInspector())

    assert plan.execution_allowed is False
    assert "Clarify the exact outcome you want." in plan.steps


def test_system_inspector_failure_falls_back_safely() -> None:
    plan = ActionPlanner().plan("my laptop is slow", _BrokenInspector())

    assert plan.observations == ["System data unavailable"]
    assert plan.execution_allowed is False
