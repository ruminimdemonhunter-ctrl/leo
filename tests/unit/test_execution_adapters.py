from execution.adapters.application_adapter import ApplicationAdapter
from execution.adapters.filesystem_adapter import FilesystemAdapter
from execution.adapters.process_adapter import ProcessAdapter


class _Memory:
    def __init__(self, rss: int = 0) -> None:
        self.rss = rss


class _Proc:
    def __init__(self, pid: int, name: str, cpu_percent: float, rss: int) -> None:
        self.info = {
            "pid": pid,
            "name": name,
            "cpu_percent": cpu_percent,
            "memory_info": _Memory(rss=rss),
        }


class _FakePsutil:
    NoSuchProcess = RuntimeError
    AccessDenied = PermissionError

    @staticmethod
    def process_iter(attrs: list[str]):
        _ = attrs
        return [
            _Proc(1, "alpha", 10.0, 100),
            _Proc(2, "beta", 20.0, 200),
        ]


def test_application_adapter_safe_existence_check() -> None:
    adapter = ApplicationAdapter()

    result = adapter.execute("application.launch", "python")

    assert result["operation"] == "application.existence_check"
    assert result["launch_performed"] is False


def test_filesystem_adapter_read_and_list(sandbox_tmp_path) -> None:
    adapter = FilesystemAdapter()
    file_path = sandbox_tmp_path / "note.txt"
    file_path.write_text("hello world", encoding="utf-8")

    read_result = adapter.execute("filesystem.read", str(file_path), {"max_bytes": 20})
    list_result = adapter.execute("filesystem.list", str(sandbox_tmp_path), {"limit": 10})

    assert read_result["operation"] == "filesystem.read"
    assert "hello world" in read_result["content"]
    assert list_result["operation"] == "filesystem.list"
    assert any(entry["name"] == "note.txt" for entry in list_result["entries"])


def test_process_adapter_inspection(monkeypatch) -> None:
    from execution.adapters import process_adapter as module

    monkeypatch.setattr(module, "psutil", _FakePsutil)

    adapter = ProcessAdapter()
    result = adapter.execute("process.inspect", "system", {"limit": 1})

    assert result["operation"] == "process.inspect"
    assert len(result["running_processes"]) == 2
    assert len(result["top_cpu_consumers"]) == 1
