from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import platform

try:
    import psutil
except ImportError:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore[assignment]


@dataclass(frozen=True, slots=True)
class SystemStatus:
    os: str
    cpu_percent: float
    memory_percent: float
    uptime: float


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    pid: int
    name: str
    cpu_percent: float
    memory_percent: float


@dataclass(frozen=True, slots=True)
class SystemResources:
    cpu_percent: float
    cpu_count: int
    memory_total: int
    memory_used: int
    memory_percent: float
    disk_total: int
    disk_used: int
    disk_percent: float


@dataclass(frozen=True, slots=True)
class SystemContext:
    active_processes: list[str]
    top_cpu_process: str | None
    top_memory_process: str | None


class SystemInspector:
    """Read-only system inspection over psutil."""

    def get_status(self) -> SystemStatus:
        try:
            os_name = _os_name()
            if psutil is None:
                return SystemStatus(os=os_name, cpu_percent=0.0, memory_percent=0.0, uptime=0.0)
            boot_time = float(psutil.boot_time())
            uptime = max((datetime.now(UTC).timestamp() - boot_time), 0.0)
            return SystemStatus(
                os=os_name,
                cpu_percent=float(psutil.cpu_percent(interval=None)),
                memory_percent=float(psutil.virtual_memory().percent),
                uptime=uptime,
            )
        except Exception:
            return SystemStatus(os=_os_name(), cpu_percent=0.0, memory_percent=0.0, uptime=0.0)

    def get_processes(self, limit: int = 10) -> list[ProcessInfo]:
        safe_limit = limit if limit > 0 else 10
        try:
            if psutil is None:
                return []
            processes: list[ProcessInfo] = []
            for process in psutil.process_iter(attrs=["pid", "name", "cpu_percent", "memory_percent"]):
                try:
                    info = process.info
                    processes.append(
                        ProcessInfo(
                            pid=int(info.get("pid", 0)),
                            name=str(info.get("name") or "unknown"),
                            cpu_percent=float(info.get("cpu_percent") or 0.0),
                            memory_percent=float(info.get("memory_percent") or 0.0),
                        )
                    )
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
            return sorted(processes, key=lambda process: process.cpu_percent, reverse=True)[:safe_limit]
        except Exception:
            return []

    def get_resources(self) -> SystemResources:
        try:
            if psutil is None:
                return _fallback_resources()
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            return SystemResources(
                cpu_percent=float(psutil.cpu_percent(interval=None)),
                cpu_count=int(psutil.cpu_count() or 0),
                memory_total=int(memory.total),
                memory_used=int(memory.used),
                memory_percent=float(memory.percent),
                disk_total=int(disk.total),
                disk_used=int(disk.used),
                disk_percent=float(disk.percent),
            )
        except Exception:
            return _fallback_resources()

    def get_context(self, limit: int = 5) -> SystemContext:
        safe_limit = limit if limit > 0 else 5
        try:
            processes = self.get_processes(limit=max(safe_limit, 10))
            top_cpu = processes[0].name if processes else None
            by_memory = sorted(processes, key=lambda process: process.memory_percent, reverse=True)
            top_memory = by_memory[0].name if by_memory else None
            active_processes = [process.name for process in processes[:safe_limit]]
            return SystemContext(
                active_processes=active_processes,
                top_cpu_process=top_cpu,
                top_memory_process=top_memory,
            )
        except Exception:
            return SystemContext(active_processes=[], top_cpu_process=None, top_memory_process=None)


def _fallback_resources() -> SystemResources:
    return SystemResources(
        cpu_percent=0.0,
        cpu_count=0,
        memory_total=0,
        memory_used=0,
        memory_percent=0.0,
        disk_total=0,
        disk_used=0,
        disk_percent=0.0,
    )


def _os_name() -> str:
    system = platform.system() or "Unknown"
    release = platform.release() or ""
    return f"{system} {release}".strip()
