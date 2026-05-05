from pathlib import Path

from intelligence.planning.workspace_preparation_planner import WorkspacePreparationPlanner
from memory.core.project_memory import ProjectWorkspace
from perception.files.project_inspector import ProjectInspector


def test_workspace_preparation_plan_for_python_project(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "python_project"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname='leo'\n", encoding="utf-8")
    (root / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "tests").mkdir()
    workspace = ProjectWorkspace.create(name="leo", path=str(root))
    brief = ProjectInspector(project_root=sandbox_tmp_path).brief(workspace)

    plan = WorkspacePreparationPlanner().plan(project=workspace, brief=brief)

    descriptions = [step.description for step in plan.recommended_steps]
    assert plan.detected_project_type == "Python project"
    assert any("python -m pytest" in description for description in descriptions)
    assert any(step.type == "open_allowed_app" and step.requires_confirmation for step in plan.recommended_steps)


def test_workspace_preparation_plan_for_flutter_project(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "flutter_project"
    root.mkdir()
    (root / "pubspec.yaml").write_text("name: app\n", encoding="utf-8")
    (root / "lib").mkdir()
    workspace = ProjectWorkspace.create(name="flutter", path=str(root))
    brief = ProjectInspector(project_root=sandbox_tmp_path).brief(workspace)

    plan = WorkspacePreparationPlanner().plan(project=workspace, brief=brief)

    assert plan.detected_project_type == "Flutter project"
    assert any("flutter test" in step.description for step in plan.recommended_steps)


def test_workspace_preparation_plan_for_node_project(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "node_project"
    root.mkdir()
    (root / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")
    (root / "src").mkdir()
    workspace = ProjectWorkspace.create(name="node", path=str(root))
    brief = ProjectInspector(project_root=sandbox_tmp_path).brief(workspace)

    plan = WorkspacePreparationPlanner().plan(project=workspace, brief=brief)

    assert plan.detected_project_type == "Node project"
    assert any("npm test" in step.description for step in plan.recommended_steps)


def test_workspace_preparation_plan_for_generic_project(sandbox_tmp_path: Path) -> None:
    root = sandbox_tmp_path / "generic_project"
    root.mkdir()
    (root / "README.md").write_text("# generic\n", encoding="utf-8")
    workspace = ProjectWorkspace.create(name="generic", path=str(root))
    brief = ProjectInspector(project_root=sandbox_tmp_path).brief(workspace)

    plan = WorkspacePreparationPlanner().plan(project=workspace, brief=brief)

    assert plan.detected_project_type == "Generic project"
    assert any("No specific test command was identified" in warning for warning in plan.warnings)
