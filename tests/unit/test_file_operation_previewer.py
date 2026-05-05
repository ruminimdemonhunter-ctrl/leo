from perception.files.file_inspector import FileInspector, FileItem
from execution.safety.file_operation_preview import FileOperationPreviewer


class _StubInspector(FileInspector):
    def __init__(self, items: list[FileItem]) -> None:
        self._items = items

    def list_items(self, location_key: str, limit: int = 20) -> list[FileItem]:
        _ = location_key
        _ = limit
        return list(self._items)


def test_preview_includes_folders_to_create_and_file_moves() -> None:
    items = [
        FileItem(name="report.pdf", kind="file", size_bytes=100, modified_at="2026-05-04"),
        FileItem(name="photo.png", kind="file", size_bytes=100, modified_at="2026-05-04"),
        FileItem(name="archive.zip", kind="file", size_bytes=100, modified_at="2026-05-04"),
        FileItem(name="Projects", kind="folder", size_bytes=None, modified_at="2026-05-04"),
    ]

    preview = FileOperationPreviewer().preview_organize("downloads", _StubInspector(items))

    assert preview.execution_allowed is False
    assert preview.folders_to_create == ["Documents", "Images", "Archives"]
    assert [(move.source_name, move.target_folder) for move in preview.files_to_move] == [
        ("report.pdf", "Documents"),
        ("photo.png", "Images"),
        ("archive.zip", "Archives"),
    ]
    assert "existing folders are not moved" in preview.ignored


def test_preview_unknown_extensions_go_to_other_and_collisions_are_ignored() -> None:
    items = [
        FileItem(name="data.xyz", kind="file", size_bytes=100, modified_at="2026-05-04"),
        FileItem(name="DATA.xyz", kind="file", size_bytes=100, modified_at="2026-05-04"),
    ]

    preview = FileOperationPreviewer().preview_organize("downloads", _StubInspector(items))

    assert preview.execution_allowed is False
    assert preview.files_to_move[0].target_folder == "Other"
    assert "files with unknown type go to Other" in preview.ignored
    assert "Skipped DATA.xyz: target collision" in preview.ignored


def test_preview_handles_no_movable_files() -> None:
    items = [FileItem(name="Projects", kind="folder", size_bytes=None, modified_at="2026-05-04")]

    preview = FileOperationPreviewer().preview_organize("downloads", _StubInspector(items))

    assert preview.execution_allowed is False
    assert preview.files_to_move == []
    assert "No files available for organization preview." in preview.ignored
