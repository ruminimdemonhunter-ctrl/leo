from __future__ import annotations

import subprocess
from time import perf_counter

from execution.core.execution_result import ExecutionResult
from execution.safety.app_allowlist import ResolvedApp


class ApplicationLauncher:
    """Launches an allowlisted application with no shell and no arguments."""

    def open_app(self, resolved_app: ResolvedApp) -> ExecutionResult:
        started = perf_counter()
        try:
            subprocess.Popen([resolved_app.command])
            elapsed = int((perf_counter() - started) * 1000)
            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=True,
                execution_time_ms=elapsed,
                output={
                    "operation": "application.launch",
                    "application": resolved_app.name,
                    "command": resolved_app.command,
                },
                metadata={"shell": False},
            )
        except FileNotFoundError:
            elapsed = int((perf_counter() - started) * 1000)
            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=False,
                execution_time_ms=elapsed,
                error=f"Application is not installed or not available: {resolved_app.name}",
                metadata={"shell": False},
            )
        except Exception as error:
            elapsed = int((perf_counter() - started) * 1000)
            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=False,
                execution_time_ms=elapsed,
                error=f"Failed to open application: {error}",
                metadata={"shell": False},
            )
