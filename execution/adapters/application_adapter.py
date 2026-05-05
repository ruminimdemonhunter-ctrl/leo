from __future__ import annotations

import shutil
from pathlib import Path

from core.shared.types import JSONDict


class ApplicationAdapter:
    """Safe application adapter: existence checks only."""

    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled

    def execute(self, action_type: str, target: str, parameters: JSONDict | None = None) -> JSONDict:
        if not self._enabled:
            raise ValueError("Application adapter is disabled")
        if action_type != "application.launch":
            raise ValueError(f"Unsupported application action: {action_type}")

        _ = parameters
        exists = self.check_exists(target)
        return {
            "operation": "application.existence_check",
            "target": target,
            "exists": exists,
            "launch_performed": False,
        }

    @staticmethod
    def check_exists(application_name_or_path: str) -> bool:
        if not application_name_or_path:
            return False

        maybe_path = Path(application_name_or_path)
        if maybe_path.exists():
            return True

        if shutil.which(application_name_or_path):
            return True

        common_roots = [
            Path("C:/Program Files"),
            Path("C:/Program Files (x86)"),
        ]
        normalized_name = application_name_or_path.lower()
        for root in common_roots:
            candidate = root / application_name_or_path
            if candidate.exists():
                return True
            exe_candidate = root / f"{application_name_or_path}.exe"
            if exe_candidate.exists():
                return True
            if root.exists():
                for child in root.iterdir():
                    if child.name.lower().startswith(normalized_name):
                        return True

        return False
