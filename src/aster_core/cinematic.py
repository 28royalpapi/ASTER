"""Evidence-aware ASTER construction cinematics scene-manifest generator.

The manifest bridges ASTER's element-linked schedule to an O3DE scene. It is
not a renderer and never invents engineering geometry, time, assets or approval.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

SCHEMA = "aster.cinematic.scene.v1"
LIBRARY = Path(__file__).resolve().parent / "data" / "cinematic_library_v1.json"
_REVIEWED = {"reviewed", "source_verified", "engineering_reviewed", "approved_for_visualisation"}
_REBAR_REVIEWED = {"reviewed", "engineering_reviewed", "approved_for_visualisation"}


def _read_json(path: str | Path) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def _library(path: str | Path | None) -> dict[str, Any]:
    data = _read_json(path or LIBRARY)
    groups = ("worker_roles", "machine_profiles", "action_playbooks")
    for group in groups:
        items = data.get(group)
        if not isinstance(items, list) or not items:
            raise ValueError(f"Cinematic library needs a non-empty {group} list")
        ids = [x.get("id") for x in items]
        if any(not isinstance(x, str) or not x for x in ids) or len(set(ids)) != len(ids):
            raise ValueError(f"{group} IDs must be unique and non-empty")
    return data


def _schedule_check(schedule: Mapping[str, Any]) -> list[dict[str, Any]]:
    if schedule.get("status") == "invalid":
        raise ValueError("Cannot create cinematics from an invalid ASTER schedule")
    events = schedule.get("events")
    if not isinstance(events, list):
        raise ValueError("Schedule must contain an events list")
    ids = [str(x.get("event_id", "")).strip() for x in events]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        raise ValueError("Every scheduled event requires a unique non-empty event_id")
    known = set(ids)
    graph: dict[str, tuple[str, ...]] = {}
    for event, event_id in zip(events, ids):
        dependencies = tuple(str(x) for x in event.get("prerequisites", []))
        missing = sorted(set(dependencies) - known)
        if missing:
            raise ValueError(f"Event {event_id} depends on missing events: {', '.join(missing)}")
        graph[event_id] = dependencies
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(event_id: str) -> None:
        if event_id in visiting:
            raise ValueError(f"Schedule dependency cycle detected at {event_id}")
        if event_id in visited:
            return
        visiting.add(event_id)
        for dependency in graph[event_id]:
            visit(dependency)
        visiting.remove(event_id)
        visited.add(event_id)

    for event_id in ids:
        visit(event_id)
    return events


def _interval(event: Mapping[str, Any]) -> tuple[float | None, float | None]:
    start, end = event.get("start_offset_hours"), event.get("end_offset_hours")
    if (start is None) != (end is None):
        raise ValueError(f"Event {event.get('event_id')} must have both time offsets, or neither")
    if start is None:
        return None, None
    try:
        start, end = float(start), float(end)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Event {event.get('event_id')} has non-numeric time offsets") from exc
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
        raise ValueError(f"Event {event.get('event_id')} has invalid time offsets")
    duration = event.get("duration_hours")
    if duration is not None:
        duration = float(duration)
        if not math.isfinite(duration) or duration < 0 or not math.isclose(end - start, duration, abs_tol=1e-7, rel_tol=1e-7):
            raise ValueError(f"Event {event.get('event_id')} duration does not match its time interval")
    return start * 3600.0, end * 3600.0


def _element(raw: Mapping[str, Any]) -> dict[str, Any]:
    element_id, kind = str(raw.get("element_id", "")).strip(), str(raw.get("kind", "")).strip()
    if not element_id or not kind:
        raise ValueError("Each element needs non-empty element_id and kind")
    bounds = raw.get("bounds_mm")
    if bounds is not None:
        if not isinstance(bounds, list) or len(bounds) != 6:
            raise ValueError(f"{element_id}: bounds_mm must be [minX,minY,minZ,maxX,maxY,maxZ]")
        bounds = [float(x) for x in bounds]
        if any(not math.isfinite(x) for x in bounds) or any(bounds[i] > bounds[i + 3] for i in range(3)):
            raise ValueError(f"{element_id}: invalid bounds_mm")
    return {
        "element_id": element_id, "kind": kind, "storey_id": raw.get("storey_id"),
        "geometry_uri": raw.get("geometry_uri"), "geometry_status": str(raw.get("geometry_status", "missing")),
        "geometry_asset_verified": bool(raw.get("geometry_asset_verified", False)),
        "reinforcement_geometry_uri": raw.get("reinforcement_geometry_uri"),
        "reinforcement_status": str(raw.get("reinforcement_status", "missing")),
        "reinforcement_asset_verified": bool(raw.get("reinforcement_asset_verified", False)),
        "bounds_mm": bounds, "bounds_m": [round(x * .001, 6) for x in bounds] if bounds else None,
        "centre_m": [round((bounds[i] + bounds[i + 3]) * .0005, 6) for i in range(3)] if bounds else None,
        "source_references": [str(x) for x in raw.get("source_references", [])],
    }


def _playbook(event: Mapping[str, Any], playbooks: list[dict[str, Any]]) -> dict[str, Any]:
    text = f"{event.get('phase', '')} {event.get('action', '')}".lower().replace("-", " ").replace("_", " ")
    for item in playbooks:
        if item["id"] == "general_construction":
            continue
        if any(str(term).lower() in text for term in item.get("match_any", [])):
            return item
    return next((x for x in playbooks if x["id"] == "general_construction"), playbooks[0])


def build_cinematic_manifest(*, schedule: Mapping[str, Any], elements: list[Mapping[str, Any]],
                              project_name: str, library_path: str | Path | None = None,
                              worker_assets: Mapping[str, str] | None = None,
                              machine_assets: Mapping[str, str] | None = None,
                              event_machine_profiles: Mapping[str, list[str]] | None = None,
                              output_profile: Mapping[str, Any] | None = None,
                              resource_plan: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Translate ASTER schedule + explicit geometry crosswalk into an O3DE plan."""
    schedule_id, name = str(schedule.get("schedule_id", "")).strip(), project_name.strip()
    if not schedule_id or not name:
        raise ValueError("schedule_id and project_name are required")
    events = _schedule_check(schedule)
    parsed = [_element(x) for x in elements]
    element_map = {x["element_id"]: x for x in parsed}
    if len(element_map) != len(parsed):
        raise ValueError("Cinematic element IDs must be unique")
    lib = _library(library_path)
    roles = {x["id"]: x for x in lib["worker_roles"]}
    machines = {x["id"]: x for x in lib["machine_profiles"]}
    worker_assets, machine_assets = dict(worker_assets or {}), dict(machine_assets or {})
    event_machine_profiles = dict(event_machine_profiles or {})
    resource_plan = dict(resource_plan or {})
    allocations = resource_plan.get("event_allocations", {})
    vest_colours = dict(resource_plan.get("worker_vest_colours", {}))
    issues: list[dict[str, str]] = []
    clips, actors, equipment, shots = [], {}, {}, []
    fps = (output_profile or {}).get("frames_per_second", 24)
    resolution = (output_profile or {}).get("resolution", [3840, 2160])
    if not isinstance(fps, int) or isinstance(fps, bool) or fps < 1 or fps > 120:
        raise ValueError("frames_per_second must be an integer from 1 to 120")
    if not isinstance(resolution, (list, tuple)) or len(resolution) != 2 or any(not isinstance(x, int) or isinstance(x, bool) or x <= 0 for x in resolution):
        raise ValueError("resolution must contain two positive integers")

    for index, event in enumerate(events):
        event_id, element_id = str(event["event_id"]), str(event.get("element_id", "")).strip()
        if not element_id:
            raise ValueError(f"Event {event_id} has no element_id")
        start, end = _interval(event)
        timed = start is not None and end is not None
        element = element_map.get(element_id)
        playbook = _playbook(event, lib["action_playbooks"])
        visual_ok = bool(element and element["geometry_uri"] and element["geometry_asset_verified"] and element["geometry_status"] in _REVIEWED)
        if not element:
            issues.append({"code": "element_geometry_missing", "event_id": event_id, "message": f"No geometry crosswalk for {element_id}; do not invent its mesh."})
        elif not visual_ok:
            issues.append({"code": "element_geometry_review_required", "event_id": event_id, "message": f"{element_id} geometry or imported asset is unverified."})
        rebar_ok = bool(element and element["reinforcement_geometry_uri"] and element["reinforcement_asset_verified"] and element["reinforcement_status"] in _REBAR_REVIEWED)
        if playbook.get("requires_reinforcement_geometry") and not rebar_ok:
            issues.append({"code": "reinforcement_visual_evidence_missing", "event_id": event_id, "message": f"{element_id} lacks reviewed, imported reinforcement geometry. Do not synthesize bars, links, laps or anchorage."})
        if not timed:
            issues.append({"code": "event_time_unknown", "event_id": event_id, "message": "No complete event time; leave storyboard timecode unresolved."})
        allocation = allocations.get(event_id, {})
        crew_map = dict(allocation.get("crew", event.get("crew_assignments", {})))
        if resource_plan:
            role_ids = [role_id for role_id, count in crew_map.items() if int(count) > 0]
            if not role_ids:
                issues.append({"code": "crew_assignment_missing", "event_id": event_id,
                               "message": "No crew allocation was supplied for this event; do not populate the site with invented workers."})
        else:
            role_ids = list(dict.fromkeys(playbook.get("worker_roles", [])))
            crew_map = {role_id: 1 for role_id in role_ids}
        for role_id in role_ids:
            if role_id not in roles:
                raise ValueError(f"Unknown worker role in crew allocation/playbook: {role_id}")
            role = roles[role_id]
            key = f"{event_id}:{role_id}"
            vest = vest_colours.get(role_id, role.get("vest_colour", {}))
            actors[key] = {"request_id": key, "event_id": event_id, "role_id": role_id,
                           "role_name": role["name"], "headcount": int(crew_map[role_id]),
                           "asset_uri": worker_assets.get(role_id),
                           "asset_status": "reference_unverified" if worker_assets.get(role_id) else "asset_required",
                           "clothing": role["clothing"], "ppe": role["ppe"], "vest_colour": vest,
                           "character_build_notes": role["character_build_notes"],
                           "rig_requirements": role["rig_requirements"]}
        explicit_machines = list(dict.fromkeys(
            event_machine_profiles.get(event_id, [])
            + event.get("machine_profile_ids", [])
            + allocation.get("machine_profile_ids", [])
        ))
        for machine_id in explicit_machines:
            if machine_id not in machines:
                raise ValueError(f"Unknown machine profile mapped to {event_id}: {machine_id}")
            machine = machines[machine_id]
            key = f"{event.get('resource_id') or event_id}:{machine_id}"
            if key not in equipment:
                equipment[key] = {"request_id": key, "event_id": event_id, "event_ids": [],
                                  "resource_id": event.get("resource_id"),
                                  "machine_profile_id": machine_id, "asset_uri": machine_assets.get(machine_id),
                                  "asset_status": "reference_unverified" if machine_assets.get(machine_id) else "asset_required",
                                  "moving_parts": machine["moving_parts"], "safe_operating_zone": machine["safe_operating_zone"]}
            equipment[key]["event_ids"].append(event_id)
        beat_rows = []
        for bi, beat in enumerate(playbook.get("beats", [])):
            a, b = float(beat["start_fraction"]), float(beat["end_fraction"])
            if not (0 <= a < b <= 1):
                raise ValueError(f"Invalid beat time window in playbook {playbook['id']}")
            time_range = [round(start + (end - start) * a, 4), round(start + (end - start) * b, 4)] if timed else None
            beat_rows.append({"beat_id": f"{event_id}:beat:{bi+1}", "label": beat["label"],
                              "actor_roles": beat.get("actor_roles", role_ids), "animation_intent": beat["animation_intent"],
                              "interaction_target_element_id": element_id, "prop_tags": beat.get("prop_tags", []),
                              "safety_constraints": beat.get("safety_constraints", []),
                              "relative_interval": [a, b], "time_seconds": time_range,
                              "reinforcement_geometry_uri": element.get("reinforcement_geometry_uri") if element else None,
                              "requires_reinforcement_geometry": bool(beat.get("requires_reinforcement_geometry", False))})
        clips.append({"event_id": event_id, "element_id": element_id, "phase": event.get("phase"),
                      "action": event.get("action"), "prerequisites": event.get("prerequisites", []),
                      "resource_id": event.get("resource_id"), "schedule_status": event.get("schedule_status"),
                      "start_offset_hours": event.get("start_offset_hours"), "end_offset_hours": event.get("end_offset_hours"),
                      "time_seconds": [start, end] if timed else None,
                      "frame_range_exclusive": [round(start * fps), round(end * fps)] if timed else None,
                      "playbook_id": playbook["id"], "visual_state": "ready" if visual_ok else "review_required",
                      "source_references": element["source_references"] if element else [], "beats": beat_rows,
                      "crew_assignments": crew_map,
                      "equipment_assignments": allocation.get("equipment", event.get("equipment_assignments", {})),
                      "method_id": allocation.get("method_id", event.get("method_id")),
                      "method_name": allocation.get("method_name", event.get("method_name")),
                      "quantity": allocation.get("quantity", event.get("quantity")),
                      "quantity_unit": allocation.get("unit", event.get("quantity_unit")),
                      "explicit_machine_bindings": explicit_machines,
                      "shared_equipment": event.get("shared_equipment", []),
                      "safety_constraints": playbook.get("safety_constraints", [])})
        for si, shot in enumerate(playbook.get("camera_shots", [])):
            a, b = float(shot["start_fraction"]), float(shot["end_fraction"])
            if not (0 <= a < b <= 1):
                raise ValueError(f"Invalid camera time window in playbook {playbook['id']}")
            shots.append({"shot_id": f"{index+1:04d}-{si+1:02d}", "event_id": event_id,
                          "target_element_id": element_id, "shot_type": shot["shot_type"],
                          "lens_mm": shot["lens_mm"], "framing": shot["framing"], "camera_move": shot["camera_move"],
                          "relative_interval": [a, b],
                          "time_seconds": [round(start+(end-start)*a, 4), round(start+(end-start)*b, 4)] if timed else None,
                          "focus_target_m": element["centre_m"] if element else None,
                          "focus_mode": "element_bounds" if element and element["centre_m"] else "resolve_from_engine_scene"})

    for role_id in worker_assets:
        if role_id not in roles:
            raise ValueError(f"Unknown worker role asset key: {role_id}")
    for machine_id in machine_assets:
        if machine_id not in machines:
            raise ValueError(f"Unknown machine asset key: {machine_id}")
    missing_assets = [x["request_id"] for x in actors.values() if x["asset_status"] == "asset_required"] + [x["request_id"] for x in equipment.values() if x["asset_status"] == "asset_required"]
    unverified_assets = [x["request_id"] for x in actors.values() if x["asset_status"] == "reference_unverified"] + [x["request_id"] for x in equipment.values() if x["asset_status"] == "reference_unverified"]
    if missing_assets:
        issues.append({"code": "visual_assets_unbound", "event_id": "", "message": f"{len(missing_assets)} actor/equipment prefab references are not assigned."})
    if unverified_assets:
        issues.append({"code": "visual_assets_unverified", "event_id": "", "message": "Supplied actor/equipment URIs have not passed O3DE import, skeleton or prefab validation."})
    return {
        "schema": SCHEMA,
        "project": {"name": name, "schedule_id": schedule_id, "schedule_status": schedule.get("status"), "makespan_hours": schedule.get("makespan_hours")},
        "engine_target": {"name": "O3DE", "integration_mode": "renderer-neutral ASTER scene manifest; engine runtime bridge still required"},
        "coordinate_system": {"source_units": "millimetres", "runtime_units": "metres", "axis_transform": "explicit_project_transform_required"},
        "elements": parsed, "construction_events": clips, "worker_actor_requests": list(actors.values()),
        "workforce_plan": {"crew_capacity": resource_plan.get("crew_capacity", {}),
                           "vest_colours": vest_colours, "allocation_source": "resource_plan" if resource_plan else "single-role visual fallback"},
        "equipment_strategy": {"equipment_capacity": resource_plan.get("equipment_capacity", {}),
                               "selected_methods": resource_plan.get("selected_methods", {}),
                               "cost_estimate": resource_plan.get("cost_estimate", {}),
                               "economy_status": resource_plan.get("economy_status", "not_evaluated")},
        "machine_asset_requests": list(equipment.values()), "camera_shots": shots,
        "render_profile": {"renderer": "Atom PBR", "required_gems": ["Atom", "Maestro", "EMotionFX", "Camera", "PhysX5"],
                           "optional_gems": ["MotionMatching", "NvCloth", "OpenParticleSystem", "SkyAtmosphere"],
                           "resolution": list(resolution), "frames_per_second": fps,
                           "capture": "deterministic_frame_sequence_then_video_mux",
                           "cinematography": {"shutter_degrees": 180, "exposure": "physically_based", "depth_of_field": "shot_specific", "colour_management": "consistent_project_colour_pipeline"},
                           "performance_note": "4K/24 is a render target, not a real-time performance guarantee."},
        "validation": {"status": "ready_for_scene_assembly" if not issues else "scene_assembly_requires_review", "issues": issues,
                       "unbound_asset_count": len(missing_assets), "unverified_asset_count": len(unverified_assets),
                       "engineering_approval": "not_provided_by_cinematic_manifest"},
        "asset_licence_policy": lib.get("asset_licence_policy", {})
    }


def load_workflow_schedule(path: str | Path) -> tuple[dict[str, Any], str]:
    raw = _read_json(path)
    schedule = raw.get("schedule")
    if not isinstance(schedule, dict):
        raise ValueError("Workflow JSON has no schedule object")
    project = raw.get("project", {})
    name = str(project.get("project_name") or raw.get("project_name") or project.get("project_id") or "ASTER project")
    return schedule, name


def write_cinematic_manifest(manifest: Mapping[str, Any], path: str | Path) -> Path:
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target
