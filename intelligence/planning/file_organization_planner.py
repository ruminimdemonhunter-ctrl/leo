from __future__ import annotations

from dataclasses import dataclass

from perception.files.file_inspector import FileInspection, FileInspector


@dataclass(frozen=True, slots=True)
class FileOrganizationPlan:
    location: str
    observations: list[str]
    suggested_groups: list[str]
    suggested_steps: list[str]
    execution_allowed: bool
    generated_by: str


class FileOrganizationPlanner:
    def plan(self, location_key: str, inspector: FileInspector) -> FileOrganizationPlan:
        try:
            inspection = inspector.inspect(location_key)
        except Exception:
            return FileOrganizationPlan(
                location=location_key.strip().lower(),
                observations=["File inspection unavailable."],
                suggested_groups=[],
                suggested_steps=[
                    "Check whether the location is available.",
                    "Retry with another supported location.",
                ],
                execution_allowed=False,
                generated_by="local-file-organization-planner",
            )

        if inspection.file_count <= 0:
            return FileOrganizationPlan(
                location=inspection.location,
                observations=["No visible files found."],
                suggested_groups=[],
                suggested_steps=["Add or inspect another supported location."],
                execution_allowed=False,
                generated_by="local-file-organization-planner",
            )

        observations = _build_observations(inspection)
        suggested_groups = _suggested_groups_for_inspection(inspection)
        suggested_steps = [
            "Review the largest files first.",
            "Decide which files are still needed.",
            "Group files by type.",
            "Keep folders unchanged unless you review them manually.",
        ]
        return FileOrganizationPlan(
            location=inspection.location,
            observations=observations,
            suggested_groups=suggested_groups,
            suggested_steps=suggested_steps,
            execution_allowed=False,
            generated_by="local-file-organization-planner",
        )


_GROUP_EXTENSION_MAP: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Documents", (".pdf", ".doc", ".docx", ".txt", ".rtf", ".md")),
    ("Images", (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")),
    ("Videos", (".mp4", ".mkv", ".mov", ".avi", ".webm")),
    ("Audio", (".mp3", ".wav", ".m4a", ".flac", ".ogg")),
    ("Archives", (".zip", ".rar", ".7z", ".tar", ".gz")),
    ("Installers", (".exe", ".msi", ".dmg", ".pkg")),
    ("Code", (".py", ".js", ".ts", ".html", ".css", ".json", ".yaml", ".yml", ".java", ".cpp", ".c", ".cs")),
    ("Spreadsheets", (".xlsx", ".xls", ".csv")),
    ("Presentations", (".pptx", ".ppt")),
)


def categorize_extension(extension: str) -> str:
    normalized = extension.strip().lower()
    for group_name, extensions in _GROUP_EXTENSION_MAP:
        if normalized in extensions:
            return group_name
    return "Other"


def _build_observations(inspection: FileInspection) -> list[str]:
    observations = [
        f"{inspection.visible_items} visible items found.",
        f"{inspection.file_count} files and {inspection.folder_count} folders.",
    ]
    if inspection.top_extensions:
        common_types = ", ".join(extension for extension, _ in inspection.top_extensions[:3])
        observations.append(f"Common file types: {common_types}.")
    if inspection.largest_files:
        largest = inspection.largest_files[0]
        observations.append(f"Largest direct file: {largest.name} - {_format_size(largest.size_bytes or 0)}.")
    if inspection.newest_items:
        observations.append(f"Newest item: {inspection.newest_items[0].name}.")
    return observations


def _suggested_groups_for_inspection(inspection: FileInspection) -> list[str]:
    present_extensions = {extension for extension, _ in inspection.top_extensions}
    suggested_groups: list[str] = []
    for group_name, extensions in _GROUP_EXTENSION_MAP:
        matching = [extension for extension in extensions if extension in present_extensions]
        if matching:
            suggested_groups.append(f"{group_name}: {', '.join(matching)}")
    suggested_groups.append("Other: remaining files")
    return suggested_groups


def _format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "0 B"
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024**2:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024**3:
        return f"{size_bytes / (1024**2):.1f} MB"
    return f"{size_bytes / (1024**3):.1f} GB"
