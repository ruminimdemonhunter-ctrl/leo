from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from intelligence.planning.file_organization_planner import categorize_extension
from perception.files.file_inspector import FileInspector


@dataclass(frozen=True, slots=True)
class FileMovePreview:
    source_name: str
    target_folder: str
    target_name: str
    reason: str


@dataclass(frozen=True, slots=True)
class FileOperationPreview:
    location: str
    folders_to_create: list[str]
    files_to_move: list[FileMovePreview]
    ignored: list[str]
    execution_allowed: bool
    generated_by: str


@dataclass(frozen=True, slots=True)
class PendingFileMove:
    source_path: Path
    target_path: Path
    source_name: str
    target_folder: str
    target_name: str
    reason: str


@dataclass(frozen=True, slots=True)
class PendingFileOperation:
    id: str
    location_key: str
    root_path: Path
    folders_to_create: tuple[str, ...]
    moves: tuple[PendingFileMove, ...]
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        location_key: str,
        root_path: Path,
        folders_to_create: list[str],
        moves: list[PendingFileMove],
    ) -> "PendingFileOperation":
        return cls(
            id=str(uuid4()),
            location_key=location_key,
            root_path=root_path,
            folders_to_create=tuple(folders_to_create),
            moves=tuple(moves),
            created_at=datetime.now(UTC),
        )


class FileOperationPreviewer:
    def preview_organize(self, location_key: str, inspector: FileInspector) -> FileOperationPreview:
        items = inspector.list_items(location_key, limit=100)
        files = [item for item in items if item.kind == "file"]
        if not files:
            return FileOperationPreview(
                location=location_key.strip().lower(),
                folders_to_create=[],
                files_to_move=[],
                ignored=["No files available for organization preview."],
                execution_allowed=False,
                generated_by="local-file-operation-previewer",
            )

        folders_to_create: list[str] = []
        files_to_move: list[FileMovePreview] = []
        ignored = ["existing folders are not moved", "hidden/system items are skipped"]
        seen_targets: set[tuple[str, str]] = set()

        for item in files:
            extension = ""
            if "." in item.name:
                extension = "." + item.name.rsplit(".", 1)[1].lower()
            target_folder = categorize_extension(extension)
            target_name = item.name
            target_key = (target_folder, target_name.lower())
            if target_key in seen_targets:
                ignored.append(f"Skipped {item.name}: target collision")
                continue
            seen_targets.add(target_key)
            if target_folder not in folders_to_create:
                folders_to_create.append(target_folder)
            files_to_move.append(
                FileMovePreview(
                    source_name=item.name,
                    target_folder=target_folder,
                    target_name=target_name,
                    reason=f"matched {extension or 'unknown type'}",
                )
            )

        if not files_to_move:
            ignored.append("No files available for organization preview.")

        if any(move.target_folder == "Other" for move in files_to_move):
            ignored.append("files with unknown type go to Other")

        return FileOperationPreview(
            location=location_key.strip().lower(),
            folders_to_create=folders_to_create,
            files_to_move=files_to_move,
            ignored=ignored,
            execution_allowed=False,
            generated_by="local-file-operation-previewer",
        )
