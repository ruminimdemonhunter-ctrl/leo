from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from execution.safety.file_operation_preview import PendingFileOperation


@dataclass(frozen=True, slots=True)
class FileOperationResult:
    created_folders: int
    moved_files: int
    skipped: list[str]
    success: bool
    error: str | None


class FileOperationExecutor:
    def execute(self, pending_operation: PendingFileOperation) -> FileOperationResult:
        root_path = pending_operation.root_path
        skipped: list[str] = []
        created_folders = 0
        moved_files = 0

        try:
            resolved_root = root_path.resolve()
        except OSError:
            return FileOperationResult(0, 0, ["Root path is unavailable."], False, "Root path is unavailable.")

        folder_paths: dict[str, Path] = {}
        for folder_name in pending_operation.folders_to_create:
            folder_path = root_path / folder_name
            if not _is_within_root(folder_path, resolved_root):
                return FileOperationResult(
                    created_folders,
                    moved_files,
                    skipped,
                    False,
                    f"Previewed folder is outside the allowed root: {folder_name}",
                )
            folder_paths[folder_name] = folder_path

        for folder_name, folder_path in folder_paths.items():
            if folder_path.exists() and folder_path.is_symlink():
                skipped.append(f"{folder_name}: target folder is unsafe")
                continue
            if folder_path.exists():
                continue
            try:
                folder_path.mkdir(exist_ok=True)
                created_folders += 1
            except OSError as error:
                skipped.append(f"{folder_name}: could not create folder ({error})")

        for move in pending_operation.moves:
            if not _is_direct_child(move.source_path, resolved_root):
                skipped.append(f"{move.source_name}: source is outside the allowed root")
                continue
            if not _is_within_root(move.target_path, resolved_root):
                skipped.append(f"{move.source_name}: target is outside the allowed root")
                continue
            expected_parent = folder_paths.get(move.target_folder)
            if expected_parent is None or move.target_path.parent != expected_parent:
                skipped.append(f"{move.source_name}: target folder is not approved")
                continue
            if not move.source_path.exists():
                skipped.append(f"{move.source_name}: source is missing")
                continue
            if move.source_path.is_symlink():
                skipped.append(f"{move.source_name}: source is unsafe")
                continue
            if not move.source_path.is_file():
                skipped.append(f"{move.source_name}: source is not a file")
                continue
            if _is_hidden_or_system(move.source_path):
                skipped.append(f"{move.source_name}: source is hidden or system")
                continue
            if move.target_path.exists():
                skipped.append(f"{move.source_name}: target already exists")
                continue
            if move.target_path.parent.exists() and move.target_path.parent.is_symlink():
                skipped.append(f"{move.source_name}: target folder is unsafe")
                continue
            try:
                move.source_path.rename(move.target_path)
                moved_files += 1
            except OSError as error:
                skipped.append(f"{move.source_name}: move failed ({error})")

        success = moved_files > 0 and not any("outside the allowed root" in item for item in skipped)
        error = None
        if moved_files == 0 and skipped:
            error = "No files were moved."
        elif skipped:
            error = "Some files could not be moved."
        return FileOperationResult(created_folders, moved_files, skipped, success, error)


def _is_within_root(path: Path, resolved_root: Path) -> bool:
    try:
        path.resolve().relative_to(resolved_root)
        return True
    except Exception:
        if path.parent == resolved_root:
            return True
        return False


def _is_direct_child(path: Path, resolved_root: Path) -> bool:
    try:
        return path.resolve().parent == resolved_root
    except OSError:
        return path.parent == resolved_root


def _is_hidden_or_system(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    try:
        attributes = getattr(path.stat(), "st_file_attributes", 0)
    except OSError:
        return True
    hidden = 0x2
    system = 0x4
    return bool(attributes & (hidden | system))
