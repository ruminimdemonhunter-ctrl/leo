from pathlib import Path

from execution.adapters.file_operation_executor import FileOperationExecutor
from execution.safety.file_operation_preview import PendingFileMove, PendingFileOperation


def _build_operation(root: Path, moves: list[PendingFileMove], folders: list[str] | None = None) -> PendingFileOperation:
    return PendingFileOperation.create(
        location_key="downloads",
        root_path=root,
        folders_to_create=folders or ["Documents"],
        moves=moves,
    )


def test_executor_creates_previewed_folders_and_moves_files(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    source = root / "report.pdf"
    source.write_text("hello", encoding="utf-8")
    move = PendingFileMove(
        source_path=source,
        target_path=root / "Documents" / "report.pdf",
        source_name="report.pdf",
        target_folder="Documents",
        target_name="report.pdf",
        reason="matched .pdf",
    )

    result = FileOperationExecutor().execute(_build_operation(root, [move]))

    assert result.success is True
    assert result.created_folders == 1
    assert result.moved_files == 1
    assert (root / "Documents" / "report.pdf").exists()
    assert not source.exists()


def test_executor_does_not_overwrite_and_skips_missing_or_folder_sources(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    missing = root / "missing.pdf"
    folder_source = root / "Folder"
    folder_source.mkdir()
    existing_target_dir = root / "Documents"
    existing_target_dir.mkdir()
    existing_target = existing_target_dir / "report.pdf"
    existing_target.write_text("exists", encoding="utf-8")
    overwrite_source = root / "report.pdf"
    overwrite_source.write_text("new", encoding="utf-8")

    moves = [
        PendingFileMove(missing, root / "Documents" / "missing.pdf", "missing.pdf", "Documents", "missing.pdf", "matched .pdf"),
        PendingFileMove(folder_source, root / "Documents" / "Folder", "Folder", "Documents", "Folder", "matched folder"),
        PendingFileMove(overwrite_source, existing_target, "report.pdf", "Documents", "report.pdf", "matched .pdf"),
    ]

    result = FileOperationExecutor().execute(_build_operation(root, moves))

    assert result.success is False
    assert result.moved_files == 0
    assert "missing.pdf: source is missing" in result.skipped
    assert "Folder: source is not a file" in result.skipped
    assert "report.pdf: target already exists" in result.skipped
    assert overwrite_source.exists()


def test_executor_refuses_sources_or_targets_outside_root_and_uses_stored_paths(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    external = sandbox_tmp_path / "outside.txt"
    external.write_text("x", encoding="utf-8")
    source = root / "keep.txt"
    source.write_text("x", encoding="utf-8")

    moves = [
        PendingFileMove(external, root / "Documents" / "outside.txt", "outside.txt", "Documents", "outside.txt", "matched .txt"),
        PendingFileMove(source, sandbox_tmp_path / "Elsewhere" / "keep.txt", "keep.txt", "Documents", "keep.txt", "matched .txt"),
    ]

    result = FileOperationExecutor().execute(_build_operation(root, moves))

    assert result.success is False
    assert "outside.txt: source is outside the allowed root" in result.skipped
    assert "keep.txt: target is outside the allowed root" in result.skipped
    assert source.exists()
    assert external.exists()
