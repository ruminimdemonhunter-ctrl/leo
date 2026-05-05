from __future__ import annotations

from operator import itemgetter

from core.shared.types import JSONDict

try:
    import psutil
except ImportError:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore[assignment]


class ProcessAdapter:
    """Safe process adapter providing inspection-only process metadata."""

    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled

    def execute(self, action_type: str, target: str, parameters: JSONDict | None = None) -> JSONDict:
        _ = target
        if not self._enabled:
            raise ValueError("Process adapter is disabled")
        if action_type != "process.inspect":
            raise ValueError(f"Unsupported process action: {action_type}")

        parameters = parameters or {}
        limit = int(parameters.get("limit", 5))
        return self.inspect(limit=limit)

    @staticmethod
    def inspect(*, limit: int = 5) -> JSONDict:
        if psutil is None:
            return {
                "operation": "process.inspect",
                "running_processes": [],
                "top_memory_consumers": [],
                "top_cpu_consumers": [],
            }

        processes: list[JSONDict] = []
        for process in psutil.process_iter(attrs=["pid", "name", "cpu_percent", "memory_info"]):
            try:
                info = process.info
                memory_info = info.get("memory_info")
                processes.append(
                    {
                        "pid": int(info.get("pid", 0)),
                        "name": str(info.get("name") or "unknown"),
                        "cpu_percent": float(info.get("cpu_percent") or 0.0),
                        "memory_rss": int(memory_info.rss) if memory_info is not None else 0,
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        top_memory = sorted(processes, key=itemgetter("memory_rss"), reverse=True)[:limit]
        top_cpu = sorted(processes, key=itemgetter("cpu_percent"), reverse=True)[:limit]

        return {
            "operation": "process.inspect",
            "running_processes": processes,
            "top_memory_consumers": top_memory,
            "top_cpu_consumers": top_cpu,
        }
