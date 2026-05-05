from datetime import UTC, datetime
from pathlib import Path

from perception.files.file_inspector import FileInspector, SafeLocationResolver


def _touch(path: Path, *, size: int = 0, modified_at: datetime) -> None:
    path.write_bytes(b"x" * size)
    timestamp = modified_at.timestamp()
    path.touch()
    path.chmod(0o666)
    import os

    os.utime(path, (timestamp, timestamp))


def test_list_items_returns_folders_first_and_newest_first(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    older_folder = root / "A"
    newer_folder = root / "B"
    older_folder.mkdir()
    newer_folder.mkdir()
    _touch(root / "older.txt", size=10, modified_at=datetime(2026, 5, 4, 8, 0, 0, tzinfo=UTC))
    _touch(root / "newer.txt", size=20, modified_at=datetime(2026, 5, 4, 9, 0, 0, tzinfo=UTC))
    import os

    os.utime(older_folder, (datetime(2026, 5, 4, 7, 0, 0, tzinfo=UTC).timestamp(),) * 2)
    os.utime(newer_folder, (datetime(2026, 5, 4, 10, 0, 0, tzinfo=UTC).timestamp(),) * 2)

    resolver = SafeLocationResolver()
    resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]
    items = FileInspector(resolver=resolver).list_items("downloads", limit=20)

    assert [item.name for item in items] == ["B", "A", "newer.txt", "older.txt"]


def test_list_limit_and_invalid_limit_fall_back(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    for index in range(25):
        _touch(root / f"file-{index}.txt", size=index + 1, modified_at=datetime(2026, 5, 4, 8, index % 60, 0, tzinfo=UTC))

    resolver = SafeLocationResolver()
    resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]
    inspector = FileInspector(resolver=resolver)

    assert len(inspector.list_items("downloads", limit=5)) == 5
    assert len(inspector.list_items("downloads", limit=0)) == 20


def test_inspect_counts_extensions_and_sizes(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    (root / "Projects").mkdir()
    _touch(root / "report.pdf", size=200, modified_at=datetime(2026, 5, 4, 10, 0, 0, tzinfo=UTC))
    _touch(root / "notes.pdf", size=100, modified_at=datetime(2026, 5, 4, 9, 0, 0, tzinfo=UTC))
    _touch(root / "archive.zip", size=400, modified_at=datetime(2026, 5, 4, 8, 0, 0, tzinfo=UTC))

    resolver = SafeLocationResolver()
    resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]
    inspection = FileInspector(resolver=resolver).inspect("downloads")

    assert inspection.visible_items == 4
    assert inspection.folder_count == 1
    assert inspection.file_count == 3
    assert inspection.direct_file_size_bytes == 700
    assert inspection.top_extensions[0] == (".pdf", 2)
    assert inspection.largest_files[0].name == "archive.zip"


def test_recent_files_only_includes_files(sandbox_tmp_path: Path) -> None:
    downloads = sandbox_tmp_path / "Downloads"
    desktop = sandbox_tmp_path / "Desktop"
    documents = sandbox_tmp_path / "Documents"
    for folder in (downloads, desktop, documents):
        folder.mkdir()
    (downloads / "Folder").mkdir()
    _touch(downloads / "file1.txt", size=10, modified_at=datetime(2026, 5, 4, 8, 0, 0, tzinfo=UTC))
    _touch(desktop / "file2.txt", size=20, modified_at=datetime(2026, 5, 4, 9, 0, 0, tzinfo=UTC))

    resolver = SafeLocationResolver()
    resolver._SUPPORTED_LOCATIONS = {  # type: ignore[attr-defined]
        "downloads": downloads,
        "desktop": desktop,
        "documents": documents,
        "pictures": sandbox_tmp_path / "Pictures",
        "music": sandbox_tmp_path / "Music",
        "videos": sandbox_tmp_path / "Videos",
        "project": sandbox_tmp_path / "Project",
    }
    items = FileInspector(resolver=resolver).recent_files(limit=20)

    assert [item.name for item in items] == ["file2.txt", "file1.txt"]
    assert all(item.kind == "file" for item in items)


def test_safe_location_validation_rejects_unsafe_inputs() -> None:
    resolver = SafeLocationResolver()

    assert resolver.validate_location_key("downloads") is True
    assert resolver.validate_location_key("../downloads") is False
    assert resolver.validate_location_key(r"C:\Users") is False
    assert resolver.validate_location_key("https://example.com") is False


def test_file_inspector_handles_missing_and_permission_errors(sandbox_tmp_path: Path, monkeypatch) -> None:
    missing = sandbox_tmp_path / "Missing"
    resolver = SafeLocationResolver()
    resolver._SUPPORTED_LOCATIONS = {"downloads": missing}  # type: ignore[attr-defined]
    inspector = FileInspector(resolver=resolver)

    try:
        inspector.list_items("downloads")
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    def _raise_permission(self):
        _ = self
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "iterdir", _raise_permission)
    try:
        inspector.list_items("downloads")
        assert False, "expected PermissionError"
    except PermissionError:
        pass
