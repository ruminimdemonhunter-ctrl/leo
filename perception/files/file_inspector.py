from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
import os
from pathlib import Path
import re


@dataclass(frozen=True, slots=True)
class FileItem:
    name: str
    kind: str
    size_bytes: int | None
    modified_at: str


@dataclass(frozen=True, slots=True)
class FileInspection:
    location: str
    visible_items: int
    folder_count: int
    file_count: int
    direct_file_size_bytes: int
    top_extensions: list[tuple[str, int]]
    newest_items: list[FileItem]
    largest_files: list[FileItem]


class FileInspectionError(RuntimeError):
    pass


class FileInspectionUnavailableError(FileInspectionError):
    pass


class SafeLocationResolver:
    _SUPPORTED_LOCATIONS = {
        "downloads": Path.home() / "Downloads",
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "pictures": Path.home() / "Pictures",
        "music": Path.home() / "Music",
        "videos": Path.home() / "Videos",
        "project": Path.cwd(),
    }
    _SAFE_PATTERN = re.compile(r"^[a-z]+$")
    _UNSAFE_TOKENS = ("\\", "/", ":", "..", '"', "'", "&", "|", ";", ">", "<", "`", "$", "?", "%")

    def validate_location_key(self, location_key: str) -> bool:
        normalized = self.normalize(location_key)
        if not normalized:
            return False
        if any(token in normalized for token in self._UNSAFE_TOKENS):
            return False
        if normalized.startswith(("http://", "https://", "file://")):
            return False
        return bool(self._SAFE_PATTERN.fullmatch(normalized))

    def resolve(self, location_key: str) -> Path | None:
        if not self.validate_location_key(location_key):
            return None
        return self._SUPPORTED_LOCATIONS.get(self.normalize(location_key))

    def normalize(self, location_key: str) -> str:
        return " ".join(location_key.strip().lower().split())


class FileInspector:
    def __init__(self, *, resolver: SafeLocationResolver | None = None) -> None:
        self._resolver = resolver or SafeLocationResolver()

    def list_items(self, location_key: str, limit: int = 20) -> list[FileItem]:
        path = self._resolve_existing_path(location_key)
        items = self._visible_items(path)
        sorted_items = sorted(items, key=_file_sort_key)
        return [_to_file_item(entry) for entry in sorted_items[: _sanitize_limit(limit)]]

    def inspect(self, location_key: str) -> FileInspection:
        path = self._resolve_existing_path(location_key)
        items = self._visible_items(path)
        folders = [entry for entry in items if entry.is_dir()]
        files = [entry for entry in items if entry.is_file()]
        direct_size = sum(_safe_file_size(entry) for entry in files)
        extensions = Counter(_normalized_extension(entry) for entry in files if _normalized_extension(entry))
        newest_items = [_to_file_item(entry) for entry in sorted(items, key=_newest_sort_key)[:5]]
        largest_files = [_to_file_item(entry) for entry in sorted(files, key=_largest_file_sort_key)[:5]]
        return FileInspection(
            location=self._resolver.normalize(location_key),
            visible_items=len(items),
            folder_count=len(folders),
            file_count=len(files),
            direct_file_size_bytes=direct_size,
            top_extensions=extensions.most_common(5),
            newest_items=newest_items,
            largest_files=largest_files,
        )

    def recent_files(self, limit: int = 20) -> list[FileItem]:
        recent: list[Path] = []
        for location_key in ("downloads", "desktop", "documents"):
            path = self._resolver.resolve(location_key)
            if path is None or not path.exists() or not path.is_dir():
                continue
            try:
                recent.extend(entry for entry in self._visible_items(path) if entry.is_file())
            except PermissionError:
                continue
            except OSError:
                continue
        sorted_items = sorted(recent, key=_newest_sort_key)
        return [_to_file_item(entry) for entry in sorted_items[: _sanitize_limit(limit)]]

    def _resolve_existing_path(self, location_key: str) -> Path:
        path = self._resolver.resolve(location_key)
        if path is None:
            raise ValueError("unsupported")
        try:
            if not path.exists() or not path.is_dir():
                raise FileNotFoundError(str(path))
        except FileNotFoundError:
            raise
        except PermissionError as error:
            raise PermissionError(str(path)) from error
        except OSError as error:
            raise FileInspectionError(str(path)) from error
        return path

    def _visible_items(self, path: Path) -> list[Path]:
        try:
            entries = list(path.iterdir())
        except PermissionError as error:
            raise PermissionError(str(path)) from error
        except OSError as error:
            raise FileInspectionError(str(path)) from error
        return [entry for entry in entries if _is_visible(entry)]


def _sanitize_limit(limit: int) -> int:
    return limit if limit > 0 else 20


def _is_visible(path: Path) -> bool:
    name = path.name
    if not name or name.startswith("."):
        return False
    try:
        attributes = getattr(path.stat(), "st_file_attributes", 0)
    except OSError:
        return False
    hidden = getattr(stat_module(), "FILE_ATTRIBUTE_HIDDEN", 0x2)
    system = getattr(stat_module(), "FILE_ATTRIBUTE_SYSTEM", 0x4)
    return not bool(attributes & (hidden | system))


def _safe_file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _modified_at(path: Path) -> str:
    try:
        timestamp = path.stat().st_mtime
    except OSError:
        return "unknown"
    return datetime.fromtimestamp(timestamp, tz=UTC).strftime("%Y-%m-%d")


def _to_file_item(path: Path) -> FileItem:
    kind = "folder" if path.is_dir() else "file"
    size = None if kind == "folder" else _safe_file_size(path)
    return FileItem(name=path.name, kind=kind, size_bytes=size, modified_at=_modified_at(path))


def _normalized_extension(path: Path) -> str:
    if not path.suffix:
        return "[no extension]"
    return path.suffix.lower()


def _file_sort_key(path: Path) -> tuple[int, float, str]:
    folder_rank = 0 if path.is_dir() else 1
    return (folder_rank, -_safe_mtime(path), path.name.lower())


def _newest_sort_key(path: Path) -> tuple[float, str]:
    return (-_safe_mtime(path), path.name.lower())


def _largest_file_sort_key(path: Path) -> tuple[int, float, str]:
    return (-_safe_file_size(path), -_safe_mtime(path), path.name.lower())


def _safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def stat_module():
    import stat

    return stat
