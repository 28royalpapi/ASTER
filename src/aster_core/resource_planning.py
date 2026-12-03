"""Resource-aware construction rescheduling for ASTER's 4D simulation.

Crew productivity is an explicit, reviewable planning input. Method benchmarks
are tagged with their study scope; site data overrides them. This module never
claims a cheapest method unless comparable rates and costs are supplied.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

from .schedule_4d import Project4DSchedule, ScheduledEvent

CATALOGUE = Path(__file__).resolve().parent / "data" / "resource_presets_v1.json"


def _load(path: str | Path) -> dict[str, Any]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read resource catalogue/plan {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return raw


def _count_map(raw: Mapping[str, Any], label: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{label} keys must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{label}.{key} must be a non-negative integer")
        result[key] = value
    return result


def _finite_positive(value: Any, label: str, *, allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number) or (number < 0 if allow_zero else number <= 0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{label} must be finite and {qualifier}")
    return number


def _event_order(events: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    ids = [str(x.get("event_id", "")).strip() for x in events]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        raise ValueError("Every schedule event needs a unique non-empty event_id")
    by_id = dict(zip(ids, events))
    order = {event_id: i for i, event_id in enumerate(ids)}
    for event_id, event in by_id.items():
        missing = sorted(set(event.get("prerequisites", [])) - set(by_id))
        if missing:
            raise ValueError(f"{event_id} has missing prerequisites: {', '.join(missing)}")
    done: set[str] = set()
    visiting: set[str] = set()
    result: list[Mapping[str, Any]] = []

    def visit(event_id: str) -> None:
        if event_id in visiting:
            raise ValueError(f"Schedule dependency cycle at {event_id}")
        if event_id in done:
            return
        visiting.add(event_id)
        for dep in by_id[event_id].get("prerequisites", []):
            visit(dep)
        visiting.remove(event_id)
        done.add(event_id)
        result.append(by_id[event_id])

    for event_id in sorted(ids, key=order.get):
        visit(event_id)
    return result


def _select_method(activity: Mapping[str, Any], plan: Mapping[str, Any],
                   methods: Mapping[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    family = activity.get("method_family")
    if not family:
        return None
    if family not in methods:
        raise ValueError(f"Unknown method family: {family}")
    selected = activity.get("method_id") or plan.get("selected_methods", {}).get(family)
    if selected is None:
        selected = next((x["id"] for x in methods[family] if x.get("is_default")), None)
    method = next((x for x in methods[family] if x["id"] == selected), None)
    if method is None:
        raise ValueError(f"Unknown method {selected!r} for family {family}")
    return method


def _build_activity(event: Mapping[str, Any], activity: Mapping[str, Any],
                    method: Mapping[str, Any] | None, crew_capacity: Mapping[str, int],
                    crew_overrides: Mapping[str, int], shift_hours: float,
                    project_context: Mapping[str, Any]) -> dict[str, Any]:
    event_id = str(event["event_id"])
    quantity = _finite_positive(activity.get("quantity"), f"{event_id}.quantity", allow_zero=True)
    unit = str(activity.get("unit", "")).strip()
    if not unit:
        raise ValueError(f"{event_id} must specify a quantity unit")
    base_crew = _count_map(activity.get("base_crew") or (method or {}).get("base_crew", {}), f"{event_id}.base_crew")
    if not base_crew:
        raise ValueError(f"{event_id} requires a non-empty baseline crew")
    max_crew_raw = activity.get("max_crew") or (method or {}).get("max_crew") or {
        role: max(count, math.ceil(count * 2)) for role, count in base_crew.items()
    }
    max_crew = _count_map(max_crew_raw, f"{event_id}.max_crew")
    allocations: dict[str, int] = {}
    requested_crew = _count_map(activity.get("crew_assignments", {}), f"{event_id}.crew_assignments")
    for role, base_count in base_crew.items():
        if role not in max_crew or max_crew[role] < base_count:
            raise ValueError(f"{event_id}.max_crew.{role} cannot be below its baseline crew")
        available = crew_capacity.get(role, base_count)
        if role in requested_crew:
            used = requested_crew[role]
            if used > available:
                raise ValueError(f"{event_id} assigns {used} {role}, but only {available} are available on site")
            if used > max_crew[role]:
                raise ValueError(f"{event_id} assignment for {role} exceeds the activity maximum {max_crew[role]}")
        else:
            used = min(available, max_crew[role]) if role in crew_overrides else min(base_count, available)
        if base_count > 0 and used == 0:
            raise ValueError(f"{event_id} needs at least one {role}; increase its crew count")
        allocations[role] = used
    extra_roles = set(requested_crew) - set(base_crew)
    if extra_roles:
        raise ValueError(f"{event_id} crew assignments contain roles outside its baseline: {', '.join(sorted(extra_roles))}")

    base_total = sum(base_crew.values())
    used_total = sum(allocations.values())
    if base_total <= 0 or used_total <= 0:
        raise ValueError(f"{event_id} has an empty crew")
    exponent = float(activity.get("crew_response_exponent", 0.65))
    max_speedup = _finite_positive(activity.get("max_crew_speedup", (method or {}).get("max_crew_speedup", 1.4)),
                                   f"{event_id}.max_crew_speedup")
    if exponent <= 0 or exponent > 1 or not math.isfinite(exponent):
        raise ValueError(f"{event_id}.crew_response_exponent must be in (0, 1]")
    crew_factor = min(max_speedup, (used_total / base_total) ** exponent)

    input_rate = activity.get("output_per_shift")
    benchmark_rate = (method or {}).get("benchmark_output_per_shift")
    benchmark_unit = (method or {}).get("benchmark_unit")
    evidence = activity.get("productivity_evidence_reference") or (method or {}).get("productivity_source")
    rate_basis = "project_input"
    if input_rate is not None:
        output_per_shift = _finite_positive(input_rate, f"{event_id}.output_per_shift")
    elif benchmark_rate is not None:
        storeys = project_context.get("storey_count")
        max_storeys = (method or {}).get("benchmark_max_storeys")
        if storeys is None or (max_storeys is not None and int(storeys) > int(max_storeys)):
            raise ValueError(f"{event_id} is outside the published benchmark scope; enter a project-specific output_per_shift")
        if benchmark_unit != unit:
            raise ValueError(f"{event_id} unit {unit!r} does not match selected method benchmark unit {benchmark_unit!r}")
        output_per_shift = _finite_positive(benchmark_rate, f"{event_id}.benchmark_output_per_shift")
        rate_basis = "published_field_benchmark"
    else:
        raise ValueError(f"{event_id} needs output_per_shift: no source benchmark exists for this work type")
    adjusted_output = output_per_shift * crew_factor
    duration_shifts = quantity / adjusted_output if quantity else 0.0
    duration_hours = duration_shifts * shift_hours

    method_resources = dict((method or {}).get("equipment_requirements", {}))
    activity_resources = _count_map(activity.get("equipment_requirements", {}), f"{event_id}.equipment_requirements")
    method_resources.update(activity_resources)
    machine_profiles = list(dict.fromkeys((method or {}).get("machine_profiles", []) + activity.get("machine_profiles", [])))
    return {
        "event_id": event_id, "quantity": quantity, "unit": unit,
        "base_output_per_shift": output_per_shift, "adjusted_output_per_shift": adjusted_output,
        "base_crew": base_crew, "crew_assignments": allocations,
        "crew_response_exponent": exponent, "crew_productivity_factor": crew_factor,
        "duration_shifts": duration_shifts, "duration_hours": duration_hours,
        "method_family": activity.get("method_family"), "method_id": (method or {}).get("id"),
        "method_name": (method or {}).get("name"), "rate_basis": rate_basis,
        "productivity_evidence_reference": evidence,
        "equipment_requirements": method_resources, "machine_profiles": machine_profiles,
        "shared_equipment": list((method or {}).get("shared_equipment", [])),
        "cost_inputs": dict(activity.get("cost_inputs", {})),
    }


def _earliest_fit(candidate: float, duration: float, loads: Mapping[str, int],
                  scheduled: list[dict[str, Any]], capacities: Mapping[str, int]) -> float | None:
    """Find the earliest non-preemptive interval that satisfies all capacities."""
    if duration == 0 or not loads:
        return candidate
    while True:
        end = candidate + duration
        jump_to: float | None = None
        for resource, demand in loads.items():
            capacity = capacities.get(resource, 0)
            if demand > capacity:
                raise ValueError(f"Resource {resource} demand {demand} exceeds available capacity {capacity}")
            users = [x for x in scheduled if x["start"] is not None and x["end"] is not None
                     and x["end"] > candidate and x["start"] < end
                     and x["loads"].get(resource, 0) > 0]
            points = sorted({candidate, end, *[max(candidate, x["start"]) for x in users],
                             *[min(end, x["end"]) for x in users]})
            conflict_end = None
            for left, right in zip(points, points[1:]):
                if right <= left:
                    continue
                midpoint = (left + right) / 2
                used = sum(x["loads"].get(resource, 0) for x in users
                           if x["start"] <= midpoint < x["end"])
                if used + demand > capacity:
                    conflict_end = min(x["end"] for x in users
                                       if x["loads"].get(resource, 0) > 0 and x["start"] <= midpoint < x["end"])
                    break
            if conflict_end is not None:
                jump_to = conflict_end if jump_to is None else min(jump_to, conflict_end)
        if jump_to is None:
            return candidate
        if jump_to <= candidate:
            raise RuntimeError("Resource scheduler failed to advance time")
        candidate = jump_to


def replan_schedule_with_resources(*, schedule: Mapping[str, Any], plan: Mapping[str, Any],
                                   catalogue_path: str | Path | None = None) -> dict[str, Any]:
    """Recalculate durations, start/finish times and resource contention."""
    if schedule.get("status") == "invalid":
        raise ValueError("Cannot resource-plan an invalid schedule")
    catalogue = _load(catalogue_path or CATALOGUE)
    if catalogue.get("schema") != "aster.resource-presets.v1":
        raise ValueError("Unsupported resource catalogue schema")
    shift_hours = _finite_positive(plan.get("calendar", {}).get("shift_hours", 8), "calendar.shift_hours")
    if shift_hours > 24:
        raise ValueError("calendar.shift_hours cannot exceed 24")
    crew_overrides = _count_map(plan.get("crew_capacity", {}), "crew_capacity")
    crew_capacity = dict(catalogue.get("default_crew_capacity", {}))
    crew_capacity.update(crew_overrides)
    equipment_overrides = _count_map(plan.get("equipment_capacity", {}), "equipment_capacity")
    equipment_capacity = dict(catalogue.get("default_equipment_capacity", {}))
    equipment_capacity.update(equipment_overrides)
    methods = catalogue.get("method_families", {})
    project_context = dict(plan.get("project", {}))
    selected_methods = dict(catalogue.get("starter_site_setup", {}).get("default_selected_methods", {}))
    selected_methods.update(plan.get("selected_methods", {}))
    plan_for_selection = dict(plan)
    plan_for_selection["selected_methods"] = selected_methods
    activities_raw = plan.get("activities", [])
    if not isinstance(activities_raw, list):
        raise ValueError("activities must be a list")
    activity_by_id: dict[str, Mapping[str, Any]] = {}
    for activity in activities_raw:
        event_id = str(activity.get("event_id", "")).strip()
        if not event_id or event_id in activity_by_id:
            raise ValueError("Each activity needs a unique event_id")
        activity_by_id[event_id] = activity
    events = schedule.get("events")
    if not isinstance(events, list):
        raise ValueError("Schedule must contain events")
    ordered = _event_order(events)
    event_ids = {str(x["event_id"]) for x in events}
    unknown_activities = sorted(set(activity_by_id) - event_ids)
    if unknown_activities:
        raise ValueError(f"Work packages refer to missing events: {', '.join(unknown_activities)}")

    prepared: dict[str, dict[str, Any]] = {}
    for event in ordered:
        event_id = str(event["event_id"])
        activity = activity_by_id.get(event_id)
        method = _select_method(activity, plan_for_selection, methods) if activity else None
        if activity:
            activity_input = dict(activity)
            if method and method.get("crew_profile"):
                profile = catalogue.get("trade_crew_defaults", {}).get(method["crew_profile"])
                if not profile:
                    raise ValueError(f"Unknown crew profile: {method['crew_profile']}")
                if not activity_input.get("base_crew"):
                    activity_input["base_crew"] = profile["base_crew"]
                if not activity_input.get("max_crew"):
                    activity_input["max_crew"] = profile["max_crew"]
                if "max_crew_speedup" not in activity_input:
                    activity_input["max_crew_speedup"] = profile.get("max_crew_speedup", method.get("max_crew_speedup", 1.4))
                # A selected method can auto-stage its baseline crew and kit.
                # An explicit user zero remains a deliberate unavailable-resource choice.
                for role, count in activity_input["base_crew"].items():
                    if role not in crew_overrides:
                        crew_capacity[role] = max(crew_capacity.get(role, 0), count)
                for equipment, count in (method.get("equipment_requirements", {}) | activity_input.get("equipment_requirements", {})).items():
                    if equipment not in equipment_overrides:
                        equipment_capacity[equipment] = max(equipment_capacity.get(equipment, 0), count)
                activity_input.setdefault("method_family", activity.get("method_family"))
            prepared[event_id] = _build_activity(event, activity_input, method, crew_capacity, crew_overrides, shift_hours, project_context)
        else:
            duration = event.get("duration_hours")
            if duration is not None:
                duration = _finite_positive(duration, f"{event_id}.duration_hours", allow_zero=True)
            prepared[event_id] = {
                "event_id": event_id, "duration_hours": duration,
                "crew_assignments": {}, "equipment_requirements": {},
                "machine_profiles": [], "shared_equipment": [],
                "rate_basis": "preserved_from_existing_schedule",
                "method_id": None, "method_name": None,
            }

    # Capacity keys are namespaced so a mason and a mixer can never collide.
    capacities: dict[str, int] = {}
    capacities.update({f"crew:{k}": v for k, v in crew_capacity.items()})
    capacities.update({f"equipment:{k}": v for k, v in equipment_capacity.items()})
    assigned: dict[str, dict[str, Any]] = {}
    committed: list[dict[str, Any]] = []
    issues: list[dict[str, str]] = []

    for event in ordered:
        event_id = str(event["event_id"])
        spec = prepared[event_id]
        dependencies = [assigned[str(x)] for x in event.get("prerequisites", [])]
        dependency_unknown = any(x["end"] is None for x in dependencies)
        earliest = max((x["end"] for x in dependencies if x["end"] is not None), default=0.0)
        duration = spec["duration_hours"]
        loads = {f"crew:{k}": v for k, v in spec.get("crew_assignments", {}).items() if v}
        loads.update({f"equipment:{k}": v for k, v in spec.get("equipment_requirements", {}).items() if v})
        # An input schedule can contain an old machine resource (for example,
        # pump-01). Once the user selects a method, that old assignment is no
        # longer authoritative; the selected method's equipment requirements
        # and capacities now drive contention.
        legacy_resource = event.get("resource_id") if not spec.get("method_id") else None
        if legacy_resource:
            resource_key = f"equipment:{legacy_resource}"
            capacities.setdefault(resource_key, 1)
            loads[resource_key] = max(loads.get(resource_key, 0), 1)

        if dependency_unknown:
            start = end = None
            status = "start_unknown"
        elif duration is None:
            start, end = earliest, None
            status = "duration_unknown"
        else:
            start = _earliest_fit(earliest, duration, loads, committed, capacities)
            end = start + duration
            status = "scheduled"

        # An earlier indefinite operation using the same resource keeps later
        # work unknown; it must never be treated as if the crew/machine were free.
        indefinite = [x for x in committed if x["end"] is None and any(x["loads"].get(k, 0) for k in loads)]
        if indefinite and start is not None:
            start = end = None
            status = "start_unknown"
        row = {
            "event": event, "start": start, "end": end, "duration": duration,
            "status": status, "loads": loads, "spec": spec,
        }
        assigned[event_id] = row
        committed.append(row)
        if status != "scheduled":
            issues.append({"code": status, "event_id": event_id,
                           "message": "Timing is unresolved because a predecessor, duration or exclusive resource is unresolved."})
        # Shared access systems are visible to the scene but not exclusive
        # production machines; several work fronts may use different bays.
    output_events = []
    for row in committed:
        event, spec = row["event"], row["spec"]
        output_events.append({
            "event_id": str(event["event_id"]), "element_id": str(event.get("element_id", "")),
            "phase": str(event.get("phase", "")), "action": str(event.get("action", "")),
            "start_offset_hours": row["start"], "end_offset_hours": row["end"],
            "duration_hours": row["duration"],
            "prerequisites": list(event.get("prerequisites", [])),
            "resource_id": (event.get("resource_id") if not spec.get("method_id") else None),
            "schedule_status": row["status"],
            "crew_assignments": spec.get("crew_assignments", {}),
            "equipment_assignments": spec.get("equipment_requirements", {}),
            "machine_profile_ids": spec.get("machine_profiles", []),
            "shared_equipment": spec.get("shared_equipment", []),
            "method_family": spec.get("method_family"), "method_id": spec.get("method_id"),
            "method_name": spec.get("method_name"),
            "quantity": spec.get("quantity"), "quantity_unit": spec.get("unit"),
            "base_output_per_shift": spec.get("base_output_per_shift"),
            "adjusted_output_per_shift": spec.get("adjusted_output_per_shift"),
            "crew_productivity_factor": spec.get("crew_productivity_factor"),
            "productivity_evidence_reference": spec.get("productivity_evidence_reference"),
            "rate_basis": spec.get("rate_basis"),
        })
    unknown = [x for x in output_events if x["start_offset_hours"] is None or x["end_offset_hours"] is None]
    makespan = max((x["end_offset_hours"] for x in output_events if x["end_offset_hours"] is not None), default=0.0)
    costs: dict[str, Any] = {
        "currency": plan.get("currency"), "labour": None, "equipment": None, "total": None,
        "scope": "partial direct labour plus exclusive equipment hire/operating rates only",
        "exclusions": ["materials", "waste", "transport and deliveries", "scaffold/access hire and erection",
                       "fuel/power unless included in equipment rate", "mobilisation", "maintenance",
                       "temporary works", "site overhead", "weather and delay risk"]
    }
    labour_rates = plan.get("labour_cost_per_worker_shift", {})
    equipment_rates = plan.get("equipment_cost_per_shift", {})
    if labour_rates or equipment_rates:
        labour_cost = 0.0
        equipment_cost = 0.0
        labour_complete = True
        equipment_complete = True
        for row in committed:
            if row["duration"] is None:
                labour_complete = equipment_complete = False
                continue
            shifts = row["duration"] / shift_hours
            for role, count in row["spec"].get("crew_assignments", {}).items():
                if role not in labour_rates:
                    labour_complete = False
                else:
                    labour_cost += count * _finite_positive(labour_rates[role], f"labour_cost_per_worker_shift.{role}", allow_zero=True) * shifts
            for equipment, count in row["spec"].get("equipment_requirements", {}).items():
                if equipment not in equipment_rates:
                    equipment_complete = False
                else:
                    equipment_cost += count * _finite_positive(equipment_rates[equipment], f"equipment_cost_per_shift.{equipment}", allow_zero=True) * shifts
        costs["labour"] = round(labour_cost, 2) if labour_complete else None
        costs["equipment"] = round(equipment_cost, 2) if equipment_complete else None
        costs["total"] = round(labour_cost + equipment_cost, 2) if labour_complete and equipment_complete else None

    result = Project4DSchedule(
        schedule_id=str(schedule.get("schedule_id", "aster:resource-replanned")),
        events=tuple(ScheduledEvent(
            event_id=x["event_id"], element_id=x["element_id"], phase=x["phase"], action=x["action"],
            start_offset_hours=x["start_offset_hours"], end_offset_hours=x["end_offset_hours"],
            duration_hours=x["duration_hours"], prerequisites=tuple(x["prerequisites"]),
            resource_id=x["resource_id"], schedule_status=x["schedule_status"],
        ) for x in output_events),
        status="partially_scheduled" if unknown else "scheduled",
        issues=tuple(x["message"] for x in issues),
        makespan_hours=None if unknown else makespan,
    )
    worker_colours = dict(catalogue.get("worker_vest_colours", {}))
    worker_colours.update(plan.get("worker_vest_colours", {}))
    access_method = _select_method({"method_family": "access_system"}, plan_for_selection, methods)
    concrete_method = _select_method({"method_family": "concrete_vertical_transport"}, plan_for_selection, methods)
    site_shared = list(access_method.get("shared_equipment", [])) if access_method else []
    site_machine_profiles = list(access_method.get("machine_profiles", [])) if access_method else []
    if concrete_method:
        site_shared.extend(concrete_method.get("shared_equipment", []))
        site_machine_profiles.extend(concrete_method.get("machine_profiles", []))
    site_equipment_setup = {
        "access_method_id": access_method.get("id") if access_method else None,
        "access_method_name": access_method.get("name") if access_method else None,
        "concrete_method_id": concrete_method.get("id") if concrete_method else None,
        "concrete_method_name": concrete_method.get("name") if concrete_method else None,
        "shared_equipment": list(dict.fromkeys(site_shared)),
        "machine_profile_ids": list(dict.fromkeys(site_machine_profiles)),
        "notes": list(access_method.get("notes", [])) if access_method else [],
    }
    resource_summary = {
        "schema": "aster.resource-plan.result.v1",
        "status": "review_required" if issues else "planned",
        "calendar": {"shift_hours": shift_hours, "time_basis": "working_hours; calendar non-working periods not yet expanded"},
        "crew_capacity": crew_capacity, "equipment_capacity": equipment_capacity,
        "worker_vest_colours": worker_colours,
        "selected_methods": selected_methods,
        "site_equipment_setup": site_equipment_setup,
        "event_allocations": {x["event_id"]: {
            "crew": x["crew_assignments"], "equipment": x["equipment_assignments"],
            "method_id": x["method_id"], "method_name": x["method_name"],
            "machine_profile_ids": x["machine_profile_ids"],
            "duration_hours": x["duration_hours"], "crew_productivity_factor": x["crew_productivity_factor"],
            "quantity": x["quantity"], "unit": x["quantity_unit"],
            "rate_basis": x["rate_basis"], "productivity_evidence_reference": x["productivity_evidence_reference"]
        } for x in output_events},
        "cost_estimate": costs, "issues": issues,
        "makespan_hours": result.makespan_hours,
        "economy_status": "partial_direct_cost_comparison_only" if costs["total"] is not None else "cost_not_comparable_missing_project_rates",
        "notices": [
            "Starter crew counts are editable planning defaults, not a claimed national average.",
            "Crew-size productivity response is a capped planning heuristic until calibrated from project observations.",
            "The displayed cost is only partial direct labour and exclusive-equipment cost. It is not a complete project-cost or lowest-cost verdict.",
            "The concrete-placement field benchmarks are observations from a restricted Lagos sample, not guaranteed project output.",
        ],
    }
    return {
        "schedule": {
            "schedule_id": result.schedule_id, "events": output_events, "status": result.status,
            "issues": list(result.issues), "makespan_hours": result.makespan_hours,
        },
        "resource_plan": resource_summary,
    }
