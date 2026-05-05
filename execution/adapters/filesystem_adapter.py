from __future__ import annotations

from pathlib import Path

from core.shared.types import JSONDict


class FilesystemAdapter:
    """Safe filesystem adapter supporting read and list operations only."""

    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled

    def execute(self, action_type: str, target: str, parameters: JSONDict | None = None) -> JSONDict:
        if not self._enabled:
            raise ValueError("Filesystem adapter is disabled")

        parameters = parameters or {}
        if action_type == "filesystem.read":
            max_bytes = int(parameters.get("max_bytes", 4096))
            return self.read_file(target, max_bytes=max_bytes)
        if action_type == "filesystem.list":
            limit = int(parameters.get("limit", 50))
            return self.list_directory(target or ".", limit=limit)

        raise ValueError(f"Unsupported filesystem action: {action_type}")

    @staticmethod
    def read_file(path: str, *, max_bytes: int = 4096) -> JSONDict:
        file_path = Path(path)
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        with file_path.open("r", encoding="utf-8", errors="replace") as file_handle:
            content = file_handle.read(max_bytes)

        return {
            "operation": "filesystem.read",
            "path": str(file_path),
            "content": content,
            "truncated": file_path.stat().st_size > max_bytes,
        }

    @staticmethod
    def list_directory(path: str, *, limit: int = 50) -> JSONDict:
        directory = Path(path)
        if not directory.exists() or not directory.is_dir():
            raise NotADirectoryError(f"Directory not found: {path}")

        entries = []
        for index, child in enumerate(sorted(directory.iterdir(), key=lambda entry: entry.name.lower())):
            if index >= limit:
                break
            entries.append(
                {
                    "name": child.name,
                    "path": str(child),
                    "is_dir": child.is_dir(),
                }
            )

        return {
            "operation": "filesystem.list",
            "path": str(directory),
            "entries": entries,
            "limited": len(entries) == limit,
        }
