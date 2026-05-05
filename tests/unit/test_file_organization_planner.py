from perception.files.file_inspector import FileInspection, FileInspector, FileItem
from intelligence.planning.file_organization_planner import FileOrganizationPlanner


class _StubInspector(FileInspector):
    def __init__(self, inspection: FileInspection | None = None, *, fail: bool = False) -> None:
        self._inspection = inspection
        self._fail = fail

    def inspect(self, location_key: str) -> FileInspection:
        _ = location_key
        if self._fail:
            raise RuntimeError("broken")
        assert self._inspection is not None
        return self._inspection


def test_planner_groups_common_extensions_correctly() -> None:
    inspection = FileInspection(
        location="downloads",
        visible_items=5,
        folder_count=1,
        file_count=4,
        direct_file_size_bytes=1200,
        top_extensions=[(".pdf", 2), (".zip", 1), (".png", 1)],
        newest_items=[FileItem(name="report.pdf", kind="file", size_bytes=300, modified_at="2026-05-04")],
        largest_files=[FileItem(name="archive.zip", kind="file", size_bytes=700, modified_at="2026-05-04")],
    )

    plan = FileOrganizationPlanner().plan("downloads", _StubInspector(inspection))

    assert plan.execution_allowed is False
    assert "Common file types: .pdf, .zip, .png." in plan.observations
    assert "Documents: .pdf" in plan.suggested_groups
    assert "Images: .png" in plan.suggested_groups
    assert "Archives: .zip" in plan.suggested_groups
    assert "Other: remaining files" in plan.suggested_groups


def test_planner_handles_empty_folder() -> None:
    inspection = FileInspection(
        location="desktop",
        visible_items=2,
        folder_count=2,
        file_count=0,
        direct_file_size_bytes=0,
        top_extensions=[],
        newest_items=[],
        largest_files=[],
    )

    plan = FileOrganizationPlanner().plan("desktop", _StubInspector(inspection))

    assert plan.execution_allowed is False
    assert plan.observations == ["No visible files found."]
    assert plan.suggested_steps == ["Add or inspect another supported location."]


def test_planner_handles_inspection_failure_safely() -> None:
    plan = FileOrganizationPlanner().plan("documents", _StubInspector(fail=True))

    assert plan.execution_allowed is False
    assert plan.observations == ["File inspection unavailable."]
    assert plan.generated_by == "local-file-organization-planner"
