from pathlib import Path
import time

from memory.core.project_memory import ProjectWorkspace
from perception.files.project_inspector import ProjectInspector


def test_project_inspector_detects_python_project(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname='leo'\n", encoding="utf-8")
    (root / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "tests").mkdir()
    workspace = ProjectWorkspace.create(name="leo", path=str(root))

    brief = ProjectInspector(project_root=sandbox_tmp_path).brief(workspace)

    assert brief.likely_project_type == "Python project"
    assert "pyproject.toml" in brief.detected_indicators
    assert "requirements.txt" in brief.detected_indicators
    assert "tests folder" in brief.detected_indicators


def test_project_inspector_lists_direct_children_and_limit(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    (root / "core").mkdir()
    (root / "tests").mkdir()
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    workspace = ProjectWorkspace.create(name="leo", path=str(root))

    items = ProjectInspector(project_root=sandbox_tmp_path).list_files(workspace, limit=2)

    assert len(items) == 2
    assert items[0].kind == "folder"


def test_project_inspector_validates_names_and_paths(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    inspector = ProjectInspector(project_root=sandbox_tmp_path)

    assert inspector.validate_name("study app") is True
    assert inspector.validate_name("../bad") is False
    assert inspector.validate_project_path(str(root)) == root.resolve()
    assert inspector.validate_project_path("https://example.com") is None
    assert inspector.validate_project_path(str(sandbox_tmp_path / "missing")) is None


def test_project_recent_activity_sorted_and_limited(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    older = root / "older.py"
    newer = root / "newer.txt"
    middle = root / "middle"
    older.write_text("a", encoding="utf-8")
    time.sleep(0.02)
    middle.mkdir()
    time.sleep(0.02)
    newer.write_text("b", encoding="utf-8")
    workspace = ProjectWorkspace.create(name="leo", path=str(root))

    summary = ProjectInspector(project_root=sandbox_tmp_path).recent_activity(workspace, limit=2)

    assert len(summary.items) == 2
    assert summary.items[0].name == "newer.txt"
    assert summary.items[1].name == "middle"


def test_project_recent_activity_ignores_hidden_items(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    (root / ".hidden.py").write_text("hidden", encoding="utf-8")
    (root / "visible.py").write_text("visible", encoding="utf-8")
    workspace = ProjectWorkspace.create(name="leo", path=str(root))

    summary = ProjectInspector(project_root=sandbox_tmp_path).recent_activity(workspace, limit=10)

    assert [item.name for item in summary.items] == ["visible.py"]


def test_project_recent_activity_limit_clamps_to_50(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "leo"
    root.mkdir()
    for index in range(60):
        (root / f"file_{index}.txt").write_text(str(index), encoding="utf-8")
    workspace = ProjectWorkspace.create(name="leo", path=str(root))

    summary = ProjectInspector(project_root=sandbox_tmp_path).recent_activity(workspace, limit=100)

    assert len(summary.items) == 50
