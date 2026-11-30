"""Local DXF-to-building-to-4D workflow.

This module joins ASTER's existing site, DXF, wall, slab, printer and scheduling
modules into one reproducible offline project run. It does not infer structural
designs or fill unknown construction durations.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .construction import ConstructionEvent, build_hybrid_slab_sequence
from .dxf_io import import_dxf
from .dxf_mapping import DxfLayerRule, map_dxf_layers
from .engine import PrintPlan, plan_print
from .profiles import load_printer_profiles
from .project import ProjectDefinition
from .schedule_4d import Project4DSchedule, schedule_construction_events
from .site import SiteIssue, assess_site_context


@dataclass(frozen=True)
class FloorImportSummary:
    level_id: str
    source_file: str
    source_units_code: int
    curve_count: int
    wall_count: int
    reference_count: int
    ignored_count: int
    unmapped_layers: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class BuildingWorkflowResult:
    project_id: str
    project_name: str
    printer_profile_id: str
    status: str
    project: ProjectDefinition
    print_plan: PrintPlan
    schedule: Project4DSchedule
    floor_imports: tuple[FloorImportSummary, ...]
    site_issues: tuple[SiteIssue, ...]
    issues: tuple[str, ...]
    generated_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _resolve_path(base_dir: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base_dir / path).resolve()


def _duration_for(durations: dict[str, Any], key: str) -> float | None:
    value = durations.get(key)
    if value is None:
        return None
    number = float(value)
    if number < 0:
        raise ValueError(f"Construction duration for {key} cannot be negative")
    return number


def _build_project_from_config(
    raw: dict[str, Any],
    *,
    config_dir: Path,
) -> tuple[ProjectDefinition, tuple[FloorImportSummary, ...]]:
    normalized = json.loads(json.dumps(raw))
    floors = normalized.get("building", {}).get("floors", [])
    imports: list[FloorImportSummary] = []
    plan_references = list(normalized.get("imported_plans", []))

    for floor in floors:
        floor_plan = floor.pop("floor_plan_dxf", None)
        if not floor_plan:
            floor.setdefault("wall_paths", [])
            continue

        dxf_path = _resolve_path(config_dir, str(floor_plan))
        scale = floor.pop("dxf_unit_scale_to_mm", None)
        drawing = import_dxf(
            dxf_path,
            unit_scale_to_mm=float(scale) if scale is not None else None,
        )
        raw_rules = floor.pop("layer_rules", [])
        rules = tuple(
            DxfLayerRule(
                layer_name=str(item["layer_name"]),
                element_kind=str(item["element_kind"]),
                wall_height_mm=float(item["wall_height_mm"]) if item.get("wall_height_mm") is not None else None,
                base_elevation_mm=float(item.get("base_elevation_mm", 0)),
                source_line_basis=str(item.get("source_line_basis", "centreline")),
            )
            for item in raw_rules
        )
        mapped = map_dxf_layers(drawing, rules)
        floor["wall_paths"] = [
            {
                "element_id": f"{floor['level_id']}:{curve_id}",
                "points_mm": [list(point) for point in path.points_mm],
                "height_mm": path.height_mm,
                "base_elevation_mm": path.base_elevation_mm,
            }
            for curve_id, path in (
                (path.element_id or f"wall-{index}", path)
                for index, path in enumerate(mapped.wall_paths)
            )
        ]
        imports.append(FloorImportSummary(
            level_id=str(floor["level_id"]),
            source_file=str(dxf_path),
            source_units_code=drawing.source_units_code,
            curve_count=len(drawing.curves),
            wall_count=len(mapped.wall_paths),
            reference_count=len(mapped.reference_curves),
            ignored_count=len(mapped.ignored_curves),
            unmapped_layers=mapped.unmapped_layers,
            warnings=mapped.warnings,
        ))
        plan_references.append({
            "filename": str(dxf_path),
            "file_format": "DXF",
            "import_status": "imported_local_ascii_subset",
            "source_units": str(drawing.source_units_code),
            "source_reference": None,
        })

    normalized["imported_plans"] = plan_references
    project = ProjectDefinition.from_dict(normalized)
    return project, tuple(imports)


def _foundation_events(
    project_id: str,
    config: dict[str, Any],
) -> tuple[ConstructionEvent, ...]:
    durations = config.get("durations_hours", {})
    ids = (
        ("set_out", "survey", "Set out the approved building footprint"),
        ("excavate", "earthworks", "Excavate to the approved formation level"),
        ("prepare", "ground_preparation", "Prepare and inspect the foundation formation"),
        ("construct", "foundation", "Construct the selected foundation system"),
        ("cure", "curing", "Wait for specified foundation concrete acceptance criteria"),
        ("accept", "quality_control", "Record foundation inspection and engineer acceptance"),
    )
    events: list[ConstructionEvent] = []
    previous: str | None = None
    for key, phase, action in ids:
        event_id = f"{project_id}:foundation:{key}"
        prerequisites = (previous,) if previous else ()
        events.append(ConstructionEvent(
            event_id=event_id,
            phase=phase,
            element_id=f"{project_id}:foundation",
            action=action,
            start_offset_hours=None,
            duration_hours=_duration_for(durations, key),
            prerequisites=prerequisites,
            evidence_reference=config.get("geotechnical_reference"),
        ))
        previous = event_id
    return tuple(events)


def _slab_events(
    project: ProjectDefinition,
    durations_by_floor: dict[str, Any],
) -> tuple[ConstructionEvent, ...]:
    events: list[ConstructionEvent] = []
    for expanded in project.flattened_slab_options():
        option = expanded.option
        local = durations_by_floor.get(expanded.floor_level_id, {})
        sequence = build_hybrid_slab_sequence(
            slab_id=f"{project.project_id}:{expanded.floor_level_id}:{option.option_id}",
            printed_formwork=option.printed_formwork,
            reinforcement_required=bool(option.reinforcement_layers),
            cast_topping_required=True,
            event_durations_hours={
                key: float(value)
                for key, value in local.items()
                if value is not None
            },
        )
        events.extend(sequence.events)
    return tuple(events)


def build_local_4d_workflow(
    config_path: str | Path,
) -> BuildingWorkflowResult:
    """Build a local site-aware project, machine plan and dependency schedule."""
    source = Path(config_path).resolve()
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read ASTER building workflow configuration: {exc}") from exc

    project, imports = _build_project_from_config(raw, config_dir=source.parent)
    printer_catalogue = _resolve_path(
        source.parent,
        raw.get("printer_catalogue", "../data/printers/printer_profiles.json"),
    )
    profiles = load_printer_profiles(printer_catalogue)
    profile_id = str(raw["printer_profile_id"])
    if profile_id not in profiles:
        raise ValueError(f"Unknown printer profile ID: {profile_id}")

    process = raw.get("printing", {})
    request = project.make_plan_request(
        layer_height_mm=float(process["layer_height_mm"]),
        bead_width_mm=float(process["bead_width_mm"]),
        requested_speed_mm_s=float(process["requested_speed_mm_s"]),
    )
    plan = plan_print(request, profiles[profile_id])

    assessment_time_raw = raw.get("assessment_time")
    if assessment_time_raw:
        assessment_time = datetime.fromisoformat(str(assessment_time_raw).replace("Z", "+00:00"))
        if assessment_time.tzinfo is None:
            raise ValueError("assessment_time must include a timezone")
    else:
        assessment_time = datetime.now(timezone.utc)
    site_issues = assess_site_context(project.site, as_of=assessment_time)

    issues: list[str] = []
    for item in imports:
        issues.extend(item.warnings)
        if item.unmapped_layers:
            issues.append(
                f"{item.level_id}: unmapped CAD layers remain reference-only: {', '.join(item.unmapped_layers)}"
            )
    for item in site_issues:
        issues.append(f"{item.severity}:{item.code}: {item.message}")
    for item in plan.issues:
        issues.append(f"{item.severity}:{item.code}: {item.message}")

    all_events: list[ConstructionEvent] = list(
        _foundation_events(project.project_id, raw.get("foundation", {}))
    )
    all_events.extend(_slab_events(
        project,
        raw.get("slab_durations_by_floor", {}),
    ))

    foundation_ready = f"{project.project_id}:foundation:accept"
    wall_paths = request.wall_paths
    last_layer_by_wall: dict[str, str] = {}
    move_events_by_wall: dict[str, list[str]] = {}
    printer_resource = str(raw.get("printer_resource_id", f"printer:{profile_id}"))
    resource_assignments: dict[str, str] = {}

    for move in plan.moves:
        wall = wall_paths[move.path_index]
        wall_id = wall.element_id or f"{project.project_id}:wall-{move.path_index}"
        event_id = f"{project.project_id}:print:{wall_id}:layer:{move.layer_index}"
        prerequisites: list[str] = []
        previous = last_layer_by_wall.get(wall_id)
        if previous:
            prerequisites.append(previous)
        else:
            prerequisites.append(foundation_ready)

        duration = move.end_time_seconds - move.start_time_seconds
        all_events.append(ConstructionEvent(
            event_id=event_id,
            phase="concrete_deposition",
            element_id=wall_id,
            action=f"Deposit wall layer at absolute elevation {move.z_mm:g} mm",
            start_offset_hours=None,
            duration_hours=duration / 3600.0,
            prerequisites=tuple(prerequisites),
            geometry_layer_start=move.layer_index,
            geometry_layer_end=move.layer_index,
            evidence_reference=profile_id,
        ))
        last_layer_by_wall[wall_id] = event_id
        move_events_by_wall.setdefault(wall_id, []).append(event_id)
        resource_assignments[event_id] = printer_resource

    # Each selected slab is a separate construction sequence. An upper-floor
    # slab waits for the walls below it; its own floor walls wait for this slab.
    slab_acceptance_by_floor: dict[str, str] = {}
    for expanded in project.flattened_slab_options():
        slab_prefix = f"{project.project_id}:{expanded.floor_level_id}:{expanded.option.option_id}"
        slab_acceptance_by_floor[expanded.floor_level_id] = f"{slab_prefix}:remove_temporary_supports"

    # Add a dependency from every first-layer wall on an elevated floor to its
    # floor slab acceptance when a slab option has been selected.
    wall_floor: dict[str, str] = {}
    for floor in project.floors:
        for wall in project._resolve_floor(floor):
            wall_floor[f"{floor.level_id}:{wall.element_id or 'wall'}"] = floor.level_id

    event_index = {event.event_id: index for index, event in enumerate(all_events)}
    for wall_id, event_ids in move_events_by_wall.items():
        floor_id = next(
            (key for key in wall_floor if key.endswith(wall_id.split(":")[-1])),
            None,
        )
        if not floor_id:
            continue
        level_id = wall_floor[floor_id]
        floor = next(item for item in project.floors if item.level_id == level_id)
        if floor.elevation_mm > 0:
            slab_acceptance = slab_acceptance_by_floor.get(level_id)
            if slab_acceptance:
                first_event_id = event_ids[0]
                index = event_index[first_event_id]
                prior = all_events[index]
                all_events[index] = ConstructionEvent(
                    event_id=prior.event_id,
                    phase=prior.phase,
                    element_id=prior.element_id,
                    action=prior.action,
                    start_offset_hours=prior.start_offset_hours,
                    duration_hours=prior.duration_hours,
                    prerequisites=(slab_acceptance,),
                    geometry_layer_start=prior.geometry_layer_start,
                    geometry_layer_end=prior.geometry_layer_end,
                    evidence_reference=prior.evidence_reference,
                )
            else:
                issues.append(
                    f"{level_id}: elevated walls have no selected supporting slab option; the model remains conceptual."
                )

    # Stairs are optional process objects. The configured stair system is never
    # converted into fabricated geometry by this workflow.
    for stair in raw.get("stairs", []):
        issues.append(
            f"{stair.get('stair_id', 'stair')}: stair system recorded as a construction option; 3D stair geometry is not yet generated from this workflow."
        )

    schedule = schedule_construction_events(
        schedule_id=f"{project.project_id}:4d",
        events=all_events,
        resource_assignments=resource_assignments,
    )
    if plan.status == "blocked" or schedule.status == "invalid":
        status = "blocked"
    elif issues or schedule.status != "scheduled":
        status = "needs_review"
    else:
        status = "simulation_candidate"

    return BuildingWorkflowResult(
        project_id=project.project_id,
        project_name=project.project_name,
        printer_profile_id=profile_id,
        status=status,
        project=project,
        print_plan=plan,
        schedule=schedule,
        floor_imports=imports,
        site_issues=site_issues,
        issues=tuple(dict.fromkeys(issues)),
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
