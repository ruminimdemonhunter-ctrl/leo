from perception.system_monitor import system_inspector as module
from perception.system_monitor.system_inspector import SystemInspector


class _Memory:
    def __init__(self, *, total: int = 0, used: int = 0, percent: float = 0.0) -> None:
        self.total = total
        self.used = used
        self.percent = percent


class _Proc:
    def __init__(self, *, pid: int, name: str, cpu_percent: float, memory_percent: float) -> None:
        self.info = {
            "pid": pid,
            "name": name,
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
        }


class _FakePsutil:
    NoSuchProcess = RuntimeError
    AccessDenied = PermissionError
    ZombieProcess = RuntimeError

    @staticmethod
    def boot_time() -> float:
        return 1000.0

    @staticmethod
    def cpu_percent(interval: float | None = None) -> float:
        _ = interval
        return 23.0

    @staticmethod
    def cpu_count() -> int:
        return 8

    @staticmethod
    def virtual_memory() -> _Memory:
        return _Memory(total=16 * 1024**3, used=7 * 1024**3, percent=45.0)

    @staticmethod
    def disk_usage(path: str) -> _Memory:
        _ = path
        return _Memory(total=512 * 1024**3, used=120 * 1024**3, percent=23.0)

    @staticmethod
    def process_iter(attrs: list[str]):
        _ = attrs
        return [
            _Proc(pid=1, name="chrome.exe", cpu_percent=12.0, memory_percent=8.0),
            _Proc(pid=2, name="python.exe", cpu_percent=5.0, memory_percent=3.0),
            _Proc(pid=3, name="code.exe", cpu_percent=2.0, memory_percent=6.0),
        ]


class _BrokenPsutil:
    NoSuchProcess = RuntimeError
    AccessDenied = PermissionError
    ZombieProcess = RuntimeError

    @staticmethod
    def boot_time() -> float:
        raise RuntimeError("broken")

    @staticmethod
    def cpu_percent(interval: float | None = None) -> float:
        _ = interval
        raise RuntimeError("broken")

    @staticmethod
    def cpu_count() -> int:
        raise RuntimeError("broken")

    @staticmethod
    def virtual_memory():
        raise RuntimeError("broken")

    @staticmethod
    def disk_usage(path: str):
        _ = path
        raise RuntimeError("broken")

    @staticmethod
    def process_iter(attrs: list[str]):
        _ = attrs
        raise RuntimeError("broken")


def test_get_processes_returns_sorted_cpu_order(monkeypatch) -> None:
    monkeypatch.setattr(module, "psutil", _FakePsutil)

    processes = SystemInspector().get_processes(limit=10)

    assert [process.name for process in processes] == ["chrome.exe", "python.exe", "code.exe"]


def test_invalid_process_limit_falls_back_to_default(monkeypatch) -> None:
    monkeypatch.setattr(module, "psutil", _FakePsutil)

    processes = SystemInspector().get_processes(limit=0)

    assert len(processes) == 3


def test_system_inspector_handles_psutil_errors_safely(monkeypatch) -> None:
    monkeypatch.setattr(module, "psutil", _BrokenPsutil)

    inspector = SystemInspector()
    status = inspector.get_status()
    resources = inspector.get_resources()
    processes = inspector.get_processes(limit=10)
    context = inspector.get_context(limit=5)

    assert status.cpu_percent == 0.0
    assert resources.cpu_count == 0
    assert processes == []
    assert context.top_cpu_process is None


def test_system_inspector_returns_context(monkeypatch) -> None:
    monkeypatch.setattr(module, "psutil", _FakePsutil)

    context = SystemInspector().get_context(limit=2)

    assert context.active_processes == ["chrome.exe", "python.exe"]
    assert context.top_cpu_process == "chrome.exe"
    assert context.top_memory_process == "chrome.exe"
