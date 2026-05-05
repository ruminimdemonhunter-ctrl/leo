from __future__ import annotations

from dataclasses import dataclass

from perception.system_monitor.system_inspector import ProcessInfo, SystemInspector, SystemResources, SystemStatus


@dataclass(frozen=True, slots=True)
class ActionPlan:
    request: str
    observations: list[str]
    possible_causes: list[str]
    steps: list[str]
    next_action: str
    execution_allowed: bool
    generated_by: str


class ActionPlanner:
    """Builds safe, read-only action plans from user requests and system observations."""

    def plan(self, request: str, system_state: SystemInspector) -> ActionPlan:
        normalized = request.strip().lower()
        try:
            status = system_state.get_status()
            resources = system_state.get_resources()
            processes = system_state.get_processes(limit=5)
            system_data_available = True
        except Exception:
            status = None
            resources = None
            processes = []
            system_data_available = False

        if _matches_any(normalized, ("slow", "lag", "performance", "faster")):
            return _plan_performance(request, status, resources, processes, system_data_available)
        if _matches_any(normalized, ("files", "organize", "clean")):
            return _plan_files(request, system_data_available)
        if _matches_any(normalized, ("memory", "ram")):
            return _plan_memory(request, resources, processes, system_data_available)
        return _plan_generic(request, system_data_available)


def _plan_performance(
    request: str,
    status: SystemStatus | None,
    resources: SystemResources | None,
    processes: list[ProcessInfo],
    system_data_available: bool,
) -> ActionPlan:
    observations = _observations_or_unavailable(system_data_available)
    possible_causes: list[str] = []
    top_process = processes[0].name if processes else None

    if resources is not None:
        if resources.cpu_percent >= 70:
            observations.append(f"CPU usage: {int(round(resources.cpu_percent))}%")
            possible_causes.append("high CPU load from active applications")
        if resources.memory_percent >= 70:
            observations.append(f"Memory usage: {int(round(resources.memory_percent))}%")
            possible_causes.append("memory pressure from active applications or tabs")
    elif status is not None:
        observations.append(f"CPU usage: {int(round(status.cpu_percent))}%")
        observations.append(f"Memory usage: {int(round(status.memory_percent))}%")

    if top_process:
        observations.append(f"Top process: {top_process}")
        possible_causes.append("too many background or heavy foreground processes")

    if not possible_causes:
        possible_causes.extend(
            [
                "heavy application usage",
                "too many background processes",
            ]
        )

    steps = [
        "Save your current work.",
        "Close unused apps or browser tabs.",
        "Check startup apps and background programs.",
        "Restart your system later if performance remains slow.",
    ]
    next_action = f"Start by closing unused {top_process} windows or tabs." if top_process else "Start by closing unused high-memory apps."
    return _build_plan(request, observations, possible_causes, steps, next_action)


def _plan_files(request: str, system_data_available: bool) -> ActionPlan:
    observations = _observations_or_unavailable(system_data_available)
    observations.append("No direct filesystem inspection is available in this build.")
    possible_causes = [
        "files may be mixed across folders without a clear structure",
        "duplicate or loosely named files may slow manual organization",
    ]
    steps = [
        "Group files by type or project.",
        "Move related files into clearly named folders.",
        "Review duplicates manually before deleting anything.",
        "Keep one simple folder structure you can maintain.",
    ]
    return _build_plan(
        request,
        observations,
        possible_causes,
        steps,
        "Start by grouping one folder into clear categories.",
    )


def _plan_memory(
    request: str,
    resources: SystemResources | None,
    processes: list[ProcessInfo],
    system_data_available: bool,
) -> ActionPlan:
    observations = _observations_or_unavailable(system_data_available)
    possible_causes: list[str] = []
    top_memory = max(processes, key=lambda process: process.memory_percent).name if processes else None

    if resources is not None:
        observations.append(f"Memory usage: {int(round(resources.memory_percent))}%")
        if resources.memory_percent >= 70:
            possible_causes.append("system memory pressure is elevated")
    if top_memory:
        observations.append(f"Top memory process: {top_memory}")
        possible_causes.append("one application may be holding more memory than expected")
    if not possible_causes:
        possible_causes.append("memory use may be spread across several active apps")

    steps = [
        "Save your current work.",
        "Close unused browser tabs and apps.",
        "Review which apps need to stay open right now.",
        "Restart later if memory pressure remains high.",
    ]
    next_action = f"Start by reducing memory load from {top_memory}." if top_memory else "Start by closing unused high-memory apps."
    return _build_plan(request, observations, possible_causes, steps, next_action)


def _plan_generic(request: str, system_data_available: bool) -> ActionPlan:
    observations = _observations_or_unavailable(system_data_available)
    possible_causes = [
        "the request may need a narrower target",
        "a basic system check may help identify the next safe step",
    ]
    steps = [
        "Clarify the exact outcome you want.",
        "Check system resources and top processes.",
        "Focus on one safe manual change at a time.",
    ]
    return _build_plan(
        request,
        observations,
        possible_causes,
        steps,
        "Start by clarifying the exact issue or goal.",
    )


def _build_plan(
    request: str,
    observations: list[str],
    possible_causes: list[str],
    steps: list[str],
    next_action: str,
) -> ActionPlan:
    return ActionPlan(
        request=request,
        observations=observations,
        possible_causes=possible_causes,
        steps=steps,
        next_action=next_action,
        execution_allowed=False,
        generated_by="local-action-planner",
    )


def _observations_or_unavailable(system_data_available: bool) -> list[str]:
    return [] if system_data_available else ["System data unavailable"]


def _matches_any(request: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in request for keyword in keywords)
