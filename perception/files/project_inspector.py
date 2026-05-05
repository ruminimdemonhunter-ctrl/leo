from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import re
from uuid import uuid4

from memory.core.project_memory import ProjectWorkspace
from perception.files.file_inspector import FileItem


@dataclass(frozen=True, slots=True)
class ProjectBrief:
    name: str
    path: str
    visible_items: int
    folder_count: int
    file_count: int
    likely_project_type: str
    detected_indicators: list[str]
    suggested_actions: list[str]


@dataclass(frozen=True, slots=True)
class RecentProjectActivityItem:
    name: str
    relative_path: str
    type: str
    modified_at: str
    size_bytes: int | None = None
    extension: str | None = None


@dataclass(frozen=True, slots=True)
class RecentProjectActivitySummary:
    summary_id: str
    project_id: str
    project_name: str
    project_path: str
    generated_at: datetime
    items: tuple[RecentProjectActivityItem, ...]


class ProjectInspector:
    _SAFE_NAME_PATTERN = re.compile(r"^[a-z0-9 _-]{1,50}$")
    _BLOCKED_NAME_CHARS = ("/", "\\", ":", "..", '"', "'", "&", "|", ";", ">", "<", "`", "$")

    def __init__(self, *, project_root: Path | None = None) -> None:
        self._project_root = (project_root or Path.cwd()).resolve()

    def normalize_name(self, name: str) -> str:
        return " ".join(name.strip().lower().split())

    def validate_name(self, name: str) -> bool:
        normalized = self.normalize_name(name)
        if not normalized:
            return False
        if any(token in normalized for token in self._BLOCKED_NAME_CHARS):
            return False
        return bool(self._SAFE_NAME_PATTERN.fullmatch(normalized))

    def validate_project_path(self, path_text: str) -> Path | None:
        raw = path_text.strip()
        if not raw or raw.startswith(("http://", "https://", "file://", "\\\\")):
            return None
        try:
            path = Path(raw)
        except Exception:
            return None
        if not path.is_absolute():
            return None
        if ".." in path.parts:
            return None
        try:
            resolved = path.resolve(strict=True)
        except Exception:
            return None
        if not resolved.is_dir():
            return None
        if resolved == resolved.anchor:
            return None
        if resolved.is_symlink():
            return None
        if self._is_system_path(resolved):
            return None
        try:
            if self._is_hidden_or_system(resolved):
                return None
        except OSError:
            return None
        home = Path.home().resolve()
        if resolved != self._project_root:
            try:
                resolved.relative_to(home)
            except Exception:
                return None
        return resolved

    def brief(self, project: ProjectWorkspace) -> ProjectBrief:
        root = Path(project.path)
        items = self._visible_items(root)
        folder_names = {item.name for item in items if item.is_dir()}
        file_names = {item.name for item in items if item.is_file()}
        py_files = [item for item in items if item.is_file() and item.suffix.lower() == ".py"]
        indicators: list[str] = []

        likely_type = "Generic project"
        if "pyproject.toml" in file_names:
            indicators.append("pyproject.toml")
        if "requirements.txt" in file_names:
            indicators.append("requirements.txt")
        if "main.py" in file_names:
            indicators.append("main.py")
        if "setup.py" in file_names:
            indicators.append("setup.py")
        if "tests" in folder_names:
            indicators.append("tests folder")
        if py_files and "*.py files" not in indicators:
            indicators.append("*.py files")
        if indicators:
            likely_type = "Python project"
        elif "pubspec.yaml" in file_names or {"lib", "android"} & folder_names:
            likely_type = "Flutter project"
            if "pubspec.yaml" in file_names:
                indicators.append("pubspec.yaml")
            if "lib" in folder_names:
                indicators.append("lib folder")
            if "android" in folder_names:
                indicators.append("android folder")
        elif "package.json" in file_names or "src" in folder_names:
            likely_type = "Node project"
            if "package.json" in file_names:
                indicators.append("package.json")
            if "src" in folder_names:
                indicators.append("src folder")

        return ProjectBrief(
            name=project.name,
            path=project.path,
            visible_items=len(items),
            folder_count=sum(1 for item in items if item.is_dir()),
            file_count=sum(1 for item in items if item.is_file()),
            likely_project_type=likely_type,
            detected_indicators=indicators,
            suggested_actions=[
                "Run tests manually with: python -m pytest",
                "Inspect project files with /project files",
                "Use /plan if you want a safe action plan",
            ],
        )

    def list_files(self, project: ProjectWorkspace, limit: int = 30) -> list[FileItem]:
        root = Path(project.path)
        items = sorted(self._visible_items(root), key=_project_sort_key)
        return [_to_file_item(path) for path in items[: _sanitize_limit(limit, default=30)]]

    def recent_activity(self, project: ProjectWorkspace, limit: int = 10) -> RecentProjectActivitySummary:
        root = Path(project.path)
        sanitized_limit = _sanitize_limit(limit, default=10, maximum=50)
        items = sorted(self._visible_items(root), key=_recent_activity_sort_key)
        summary_items = tuple(_to_recent_activity_item(root, path) for path in items[:sanitized_limit])
        return RecentProjectActivitySummary(
            summary_id=str(uuid4()),
            project_id=project.id,
            project_name=project.name,
            project_path=project.path,
            generated_at=datetime.now(UTC),
            items=summary_items,
        )

    def _visible_items(self, root: Path) -> list[Path]:
        return [entry for entry in root.iterdir() if _is_visible(entry)]

    def _is_system_path(self, path: Path) -> bool:
        lowered = str(path).lower()
        blocked_prefixes = (
            str(Path.home().anchor).lower() + "windows",
            str(Path.home().anchor).lower() + "program files",
            str(Path.home().anchor).lower() + "program files (x86)",
            str(Path.home().anchor).lower() + "programdata",
        )
        return any(lowered == prefix or lowered.startswith(prefix + "\\") for prefix in blocked_prefixes)

    def _is_hidden_or_system(self, path: Path) -> bool:
        return _is_hidden_or_system(path)


def _sanitize_limit(limit: int, *, default: int, maximum: int | None = None) -> int:
    if limit <= 0:
        return default
    if maximum is not None and limit > maximum:
        return maximum
    return limit


def _is_visible(path: Path) -> bool:
    return not _is_hidden_or_system(path)


def _is_hidden_or_system(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    attributes = getattr(path.stat(), "st_file_attributes", 0)
    hidden = 0x2
    system = 0x4
    return bool(attributes & (hidden | system))


def _project_sort_key(path: Path) -> tuple[int, float, str]:
    folder_rank = 0 if path.is_dir() else 1
    return (folder_rank, -path.stat().st_mtime, path.name.lower())


def _recent_activity_sort_key(path: Path) -> tuple[float, str]:
    return (-path.stat().st_mtime, path.name.lower())


def _to_file_item(path: Path) -> FileItem:
    kind = "folder" if path.is_dir() else "file"
    size = None if kind == "folder" else path.stat().st_size
    modified = path.stat().st_mtime
    from datetime import UTC, datetime

    return FileItem(
        name=path.name,
        kind=kind,
        size_bytes=size,
        modified_at=datetime.fromtimestamp(modified, tz=UTC).strftime("%Y-%m-%d"),
    )


def _to_recent_activity_item(root: Path, path: Path) -> RecentProjectActivityItem:
    kind = "folder" if path.is_dir() else "file"
    size = None if kind == "folder" else path.stat().st_size
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    extension = path.suffix.lower() if kind == "file" and path.suffix else None
    return RecentProjectActivityItem(
        name=path.name,
        relative_path=str(path.relative_to(root)),
        type=kind,
        modified_at=modified,
        size_bytes=size,
        extension=extension,
    )
