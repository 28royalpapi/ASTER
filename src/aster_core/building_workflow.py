"""Local DXF-to-building-to-4D workflow.

This joins site evidence, DXF floor plans, typed building elements, slab choices,
printer capabilities and a project-wide dependency scheduler. It runs entirely
from local files and never invents structural capacity or process durations.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .construction import ConstructionEvent, build_stair_sequence
from .slab_sequences import build_slab_construction_sequence
from .foundation_sequences import build_foundation_construction_sequence, select_foundation_system
from .dxf_io import import_dxf
from .dxf_mapping import DxfLayerRule, map_dxf_layers
from .engine import PrintPlan, plan_print
from .profiles import load_printer_profiles
from .project import ProjectDefinition
from .schedule_4d import Project4DSchedule, schedule_construction_events
from .site import SiteIssue, assess_site_context, select_weather_forecast
from .quantity_takeoff import ActivityMaterialLink, QuantityTakeoffReport, build_quantity_takeoff, link_takeoff_to_schedule
from .standards import DesignBasisSelection, resolve_design_basis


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
    quantity_takeoff: QuantityTakeoffReport | None = None
    design_basis: DesignBasisSelection | None = None
    activity_material_links: tuple[ActivityMaterialLink, ...] = ()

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


def _copy_with_prerequisites(
    event: ConstructionEvent,
    prerequisites: tuple[str, ...],
) -> ConstructionEvent:
    return ConstructionEvent(
        event_id=event.event_id,
        phase=event.phase,
        element_id=event.element_id,
        action=event.action,
        start_offset_hours=event.start_offset_hours,
        duration_hours=event.duration_hours,
        prerequisites=prerequisites,
        geometry_layer_start=event.geometry_layer_start,
        geometry_layer_end=event.geometry_layer_end,
        evidence_reference=event.evidence_reference,
    )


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
                "element_id": str(path.element_id or f"wall-{index}"),
                "points_mm": [list(point) for point in path.points_mm],
                "height_mm": path.height_mm,
                "base_elevation_mm": path.base_elevation_mm,
            }
            for index, path in enumerate(mapped.wall_paths)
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
    return ProjectDefinition.from_dict(normalized), tuple(imports)


def build_local_4d_workflow(config_path: str | Path) -> BuildingWorkflowResult:
    """Import a local building job and generate its evidence-aware 4D preview."""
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

    assessment_raw = raw.get("assessment_time")
    if assessment_raw:
        assessment_time = datetime.fromisoformat(str(assessment_raw).replace("Z", "+00:00"))
        if assessment_time.tzinfo is None:
            raise ValueError("assessment_time must include a timezone")
    else:
        assessment_time = datetime.now(timezone.utc)
    site_issues = list(assess_site_context(project.site, as_of=assessment_time))

    planned_time = raw.get("planned_construction_time")
    if planned_time and project.site.weather_forecasts:
        target_time = datetime.fromisoformat(str(planned_time).replace("Z", "+00:00"))
        if target_time.tzinfo is None:
            raise ValueError("planned_construction_time must include a timezone")
        selection = select_weather_forecast(
            project.site.site,
            project.site.weather_forecasts,
            target_time=target_time,
        )
        if selection.status != "matched":
            site_issues.append(SiteIssue(
                "planned_weather_not_matched",
                "warning",
                "; ".join(selection.issues) if selection.issues
                else "Forecast selection requires review before weather-dependent decisions.",
            ))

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
    issues.extend(plan.estimate_limits)

    foundation_config = raw.get("foundation", {})
    foundation_durations = foundation_config.get("durations_hours", {})
    if any(value is not None for value in foundation_durations.values()):
        basis = foundation_config.get("duration_basis", "not_recorded")
        if not foundation_config.get("duration_evidence_reference"):
            issues.append(
                f"Foundation durations are recorded as {basis}; no verified method-statement or site productivity reference is attached."
            )

    slab_duration_evidence = raw.get("slab_duration_evidence_by_floor", {})
    for floor_id, options in raw.get("slab_durations_by_floor", {}).items():
        for option_id, duration_values in options.items():
            if any(value is not None for value in duration_values.values()):
                basis = slab_duration_evidence.get(floor_id, {}).get(option_id, "not_recorded")
                issues.append(
                    f"{floor_id}/{option_id} durations are recorded as {basis}; they are planning inputs until supported by project method statements and test evidence."
                )

    foundation_system_id = foundation_config.get("foundation_system_id")
    if foundation_system_id:
        foundation_system = select_foundation_system(str(foundation_system_id))
        foundation_sequence = build_foundation_construction_sequence(
            project_id=project.project_id,
            system=foundation_system,
            durations_hours=foundation_durations,
            duration_evidence_reference=foundation_config.get("duration_evidence_reference"),
        )
        all_events: list[ConstructionEvent] = list(foundation_sequence.events)
        if foundation_sequence.issues:
            issues.extend(f"foundation: {item}" for item in foundation_sequence.issues)
        foundation_ready = foundation_sequence.events[-1].event_id
    else:
        foundation_ready = f"{project.project_id}:foundation:system-selection-required"
        all_events = [ConstructionEvent(
            event_id=foundation_ready,
            phase="design_gate",
            element_id=f"{project.project_id}:foundation",
            action="Select a foundation system and provide site investigation/design evidence before construction scheduling",
            start_offset_hours=None,
            duration_hours=None,
            prerequisites=(),
        )]
        issues.append("No foundation system selected; foundation and dependent building work remain behind an explicit design gate.")

    # Convert every machine-neutral layer move into one identifiable event.
    # The printer is an exclusive resource, so different walls cannot print
    # simultaneously on the same machine.
    path_floor: dict[str, str] = {}
    for floor in project.floors:
        for wall in project._resolve_floor(floor):
            path_floor[f"{floor.level_id}:{wall.element_id or 'wall'}"] = floor.level_id

    wall_events_by_floor: dict[str, list[str]] = {}
    wall_last_event_by_id: dict[str, str] = {}
    first_event_by_wall: dict[str, str] = {}
    wall_paths = request.wall_paths
    printer_resource = str(raw.get("printer_resource_id", f"printer:{profile_id}"))
    resource_assignments: dict[str, str] = {}

    for move in plan.moves:
        wall = wall_paths[move.path_index]
        wall_id = wall.element_id or f"{project.project_id}:wall-{move.path_index}"
        floor_id = path_floor.get(wall_id, "unassigned-floor")
        event_id = f"{project.project_id}:print:{wall_id}:layer:{move.layer_index}"
        prerequisites = (wall_last_event_by_id[wall_id],) if wall_id in wall_last_event_by_id else (foundation_ready,)
        duration = (move.end_time_seconds - move.start_time_seconds) / 3600.0
        all_events.append(ConstructionEvent(
            event_id=event_id,
            phase="concrete_deposition",
            element_id=wall_id,
            action=f"Deposit wall layer at absolute elevation {move.z_mm:g} mm",
            start_offset_hours=None,
            duration_hours=duration,
            prerequisites=prerequisites,
            geometry_layer_start=move.layer_index,
            geometry_layer_end=move.layer_index,
            evidence_reference=profile_id,
        ))
        first_event_by_wall.setdefault(wall_id, event_id)
        wall_last_event_by_id[wall_id] = event_id
        wall_events_by_floor.setdefault(floor_id, []).append(event_id)
        resource_assignments[event_id] = printer_resource

    # Slab entries are alternatives. ASTER only schedules the explicitly
    # selected option for a floor; it never constructs every alternative.
    selected_slabs = raw.get("selected_slab_option_by_floor", {})
    slab_acceptance_by_floor: dict[str, str] = {}
    slab_sequence_start_by_floor: dict[str, list[str]] = {}
    available_by_floor: dict[str, dict[str, Any]] = {}
    for expanded in project.flattened_slab_options():
        available_by_floor.setdefault(expanded.floor_level_id, {})[expanded.option.option_id] = expanded.option

    floor_by_id = {floor.level_id: floor for floor in project.floors}
    for floor_id, options in available_by_floor.items():
        chosen_id = selected_slabs.get(floor_id)
        if not chosen_id:
            if floor_by_id[floor_id].elevation_mm > 0:
                gate_id = f"{project.project_id}:{floor_id}:slab-selection-required"
                all_events.append(ConstructionEvent(
                    event_id=gate_id,
                    phase="design_gate",
                    element_id=f"{project.project_id}:{floor_id}:slab",
                    action="Select one slab alternative and provide its reviewed construction sequence",
                    start_offset_hours=None,
                    duration_hours=None,
                    prerequisites=(foundation_ready,),
                ))
                slab_acceptance_by_floor[floor_id] = gate_id
                issues.append(
                    f"{floor_id}: several slab alternatives may exist; explicitly select one before upper-floor wall scheduling."
                )
            continue
        if chosen_id not in options:
            raise ValueError(f"Selected slab option {chosen_id!r} is not present on floor {floor_id}")
        option = options[chosen_id]
        local_durations = raw.get("slab_durations_by_floor", {}).get(floor_id, {}).get(chosen_id, {})
        sequence = build_slab_construction_sequence(
            slab_id=f"{project.project_id}:{floor_id}:{chosen_id}",
            option=option,
            cast_topping_required=bool(local_durations.get("cast_topping_required", True)),
            event_durations_hours={
                key: float(value) for key, value in local_durations.items()
                if key != "cast_topping_required" and value is not None
            },
        )
        if sequence.issues:
            issues.extend(f"{floor_id}:{chosen_id}: {issue}" for issue in sequence.issues)
        slab_sequence_start_by_floor[floor_id] = [sequence.events[0].event_id]
        slab_acceptance_by_floor[floor_id] = sequence.events[-1].event_id

        elevation = floor_by_id[floor_id].elevation_mm
        supporting_walls = []
        for path_index, wall in enumerate(wall_paths):
            wall_floor_id = path_floor.get(wall.element_id or "", "")
            supporting_floor = floor_by_id.get(wall_floor_id)
            if supporting_floor and supporting_floor.elevation_mm < elevation:
                wall_top = wall.base_elevation_mm + wall.height_mm
                if wall_top <= elevation + 1e-6:
                    last_id = wall_last_event_by_id.get(wall.element_id or "")
                    if last_id:
                        supporting_walls.append(last_id)
        prerequisites = tuple(dict.fromkeys(supporting_walls)) or (foundation_ready,)
        all_events.extend(
            _copy_with_prerequisites(event, prerequisites)
            if index == 0 else event
            for index, event in enumerate(sequence.events)
        )

    # A missing slab selection is an explicit, untimed gate. It is not silently
    # replaced by an assumed slab or by an invented completion duration.
    for floor in project.floors:
        if floor.elevation_mm <= 0:
            continue
        slab_acceptance = slab_acceptance_by_floor.get(floor.level_id)
        for wall in wall_paths:
            wall_id = wall.element_id or ""
            if path_floor.get(wall_id) != floor.level_id:
                continue
            first_id = first_event_by_wall.get(wall_id)
            if not first_id:
                continue
            index = next(i for i, event in enumerate(all_events) if event.event_id == first_id)
            event = all_events[index]
            if slab_acceptance:
                all_events[index] = _copy_with_prerequisites(event, (slab_acceptance,))
            else:
                gate_id = f"{project.project_id}:{floor.level_id}:supporting-slab-not-selected"
                all_events.append(ConstructionEvent(
                    event_id=gate_id,
                    phase="design_gate",
                    element_id=f"{project.project_id}:{floor.level_id}:support",
                    action="Select and verify a supporting slab system before upper-floor printing",
                    start_offset_hours=None,
                    duration_hours=None,
                    prerequisites=(foundation_ready,),
                ))
                all_events[index] = _copy_with_prerequisites(event, (gate_id,))
                issues.append(f"{floor.level_id}: upper-floor wall cannot be time-scheduled without a selected supporting slab.")

    # Stair sequences are scheduled only when the process method is specified.
    # Geometry modelling remains separate and is clearly reported.
    for stair in raw.get("stairs", []):
        sequence = build_stair_sequence(
            stair_id=f"{project.project_id}:{stair['stair_id']}",
            method=str(stair["method"]),
            reinforcement_required=bool(stair.get("reinforcement_required", True)),
            event_durations_hours={
                key: float(value) for key, value in stair.get("durations_hours", {}).items()
                if value is not None
            },
        )
        floor_id = stair.get("floor_id")
        prereq = slab_acceptance_by_floor.get(floor_id, foundation_ready)
        all_events.extend(
            _copy_with_prerequisites(event, (prereq,))
            if index == 0 else event
            for index, event in enumerate(sequence.events)
        )
        issues.append(
            f"{stair['stair_id']}: stair process sequence included; stair solid geometry and reinforcement detailing are not generated by this workflow."
        )

    schedule = schedule_construction_events(
        schedule_id=f"{project.project_id}:4d",
        events=all_events,
        resource_assignments=resource_assignments,
    )
    quantity_takeoff = (
        build_quantity_takeoff(
            raw.get("quantity_takeoff"),
            print_plan_material_m3=plan.estimated_material_m3,
        )
        if "quantity_takeoff" in raw else None
    )
    design_basis = (
        resolve_design_basis(raw["design_basis"])
        if "design_basis" in raw else None
    )
    if design_basis:
        issues.extend(f"design_basis: {warning}" for warning in design_basis.warnings)
    activity_material_links = (
        link_takeoff_to_schedule(quantity_takeoff, schedule)
        if quantity_takeoff is not None else ()
    )
    if plan.status == "blocked" or schedule.status == "invalid":
        status = "blocked"
    elif any(item.severity == "blocking" for item in site_issues):
        status = "concept_only"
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
        site_issues=tuple(site_issues),
        issues=tuple(dict.fromkeys(issues)),
        generated_at=datetime.now(timezone.utc).isoformat(),
        quantity_takeoff=quantity_takeoff,
        design_basis=design_basis,
        activity_material_links=activity_material_links,
    )
