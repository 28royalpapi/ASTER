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
    spawnable_uri = raw.get("spawnable_asset_uri")
    if spawnable_uri is not None and not isinstance(spawnable_uri, str):
        raise ValueError(f"{element_id}: spawnable_asset_uri must be a string or null")
    spawnable_uri = spawnable_uri.strip() if isinstance(spawnable_uri, str) else None
    spawn_transform = raw.get("spawn_transform")
    transform_out = None
    transform_issues: list[str] = []
    if spawn_transform is not None:
        if not isinstance(spawn_transform, Mapping):
            raise ValueError(f"{element_id}: spawn_transform must be an object")
        translation = spawn_transform.get("translation_m")
        rotation = spawn_transform.get("rotation_quaternion_xyzw")
        scale = spawn_transform.get("scale")
        if not isinstance(translation, (list, tuple)) or len(translation) != 3:
            raise ValueError(f"{element_id}: spawn_transform.translation_m must have 3 values")
        if not isinstance(rotation, (list, tuple)) or len(rotation) != 4:
            raise ValueError(f"{element_id}: spawn_transform.rotation_quaternion_xyzw must have 4 values")
        if not isinstance(scale, (list, tuple)) or len(scale) != 3:
            raise ValueError(f"{element_id}: spawn_transform.scale must have 3 values")
        translation = [float(x) for x in translation]
        rotation = [float(x) for x in rotation]
        scale = [float(x) for x in scale]
        if any(not math.isfinite(x) for x in translation + rotation + scale):
            raise ValueError(f"{element_id}: spawn_transform contains non-finite values")
        qnorm = math.sqrt(sum(x*x for x in rotation))
        if not math.isclose(qnorm, 1.0, rel_tol=0.0, abs_tol=1e-4):
            raise ValueError(f"{element_id}: spawn rotation quaternion must be normalised")
        if any(x <= 0 for x in scale):
            raise ValueError(f"{element_id}: spawn scale values must be positive")
        transform_out = {
            "translation_m": translation,
            "rotation_quaternion_xyzw": rotation,
            "scale": scale,
            "verified": spawn_transform.get("verified") is True,
            "coordinate_basis": str(spawn_transform.get("coordinate_basis", "unresolved")),
        }
        if transform_out["verified"] is not True:
            transform_issues.append("spawn transform lacks project coordinate/axis verification")
        if transform_out["coordinate_basis"] in {"", "unresolved", "unknown"}:
            transform_issues.append("coordinate basis/axis conversion is unresolved")
    elif spawnable_uri:
        transform_issues.append("explicit spawn transform is missing")
    spawnable_verified = bool(raw.get("spawnable_asset_verified", False))
    root_index_raw = raw.get("spawnable_root_entity_index")
    if root_index_raw is not None and (isinstance(root_index_raw, bool) or not isinstance(root_index_raw, int) or root_index_raw < 0):
        raise ValueError(f"{element_id}: spawnable_root_entity_index must be a non-negative integer")
    root_index_verified = raw.get("spawnable_root_entity_index_verified") is True
    if spawnable_uri and (root_index_raw is None or not root_index_verified):
        transform_issues.append("Spawnable root entity index is missing or unverified")
    if spawnable_uri and not spawnable_uri.lower().endswith(".spawnable"):
        transform_issues.append("O3DE runtime prefab URI must resolve to a compiled .spawnable asset")
    if spawnable_uri and not spawnable_verified:
        transform_issues.append("O3DE spawnable asset import/build is not verified")
    return {
        "element_id": element_id, "kind": kind, "storey_id": raw.get("storey_id"),
        "geometry_uri": raw.get("geometry_uri"), "geometry_status": str(raw.get("geometry_status", "missing")),
        "geometry_asset_verified": bool(raw.get("geometry_asset_verified", False)),
        "reinforcement_geometry_uri": raw.get("reinforcement_geometry_uri"),
        "reinforcement_status": str(raw.get("reinforcement_status", "missing")),
        "reinforcement_asset_verified": bool(raw.get("reinforcement_asset_verified", False)),
        "spawnable_asset_uri": spawnable_uri,
        "spawnable_asset_verified": spawnable_verified,
        "spawnable_root_entity_index": root_index_raw,
        "spawnable_root_entity_index_verified": root_index_verified,
        "spawn_transform": transform_out,
        "spawnable_binding_status": "ready" if spawnable_uri and spawnable_verified and root_index_raw is not None and root_index_verified and transform_out and transform_out["verified"] and not transform_issues else "not_ready",
        "spawnable_binding_issues": transform_issues,
        "bounds_mm": bounds, "bounds_m": [round(x * .001, 6) for x in bounds] if bounds else None,
        "centre_m": [round((bounds[i] + bounds[i + 3]) * .0005, 6) for i in range(3)] if bounds else None,
        "source_references": [str(x) for x in raw.get("source_references", [])],
    }



def _asset_binding(raw: Any, *, kind: str, required_ppe: list[str] | None = None) -> dict[str, Any]:
    """Accept only asset references with auditable import, scale and rig/kinematic evidence."""
    if raw is None or raw == "":
        return {"asset_uri": None, "asset_status": "asset_required",
                "asset_validation": {"missing_requirements": ["asset URI"]}}
    if isinstance(raw, str):
        uri = raw.strip()
        if not uri:
            return {"asset_uri": None, "asset_status": "asset_required",
                    "asset_validation": {"missing_requirements": ["asset URI"]}}
        return {"asset_uri": uri, "asset_status": "reference_unverified",
                "asset_validation": {"missing_requirements": [
                    "structured provenance and licence", "import verification", "scale verification"
                ] + (["skeleton and rig verification", "role PPE coverage", "vest material slot"] if kind == "worker"
                     else ["kinematics and collision verification"] if kind == "machine"
                     else ["interaction/assembly verification"])}}
    if not isinstance(raw, Mapping):
        raise ValueError(f"{kind} asset binding must be a URI string or object")
    uri = str(raw.get("uri", "")).strip()
    if not uri:
        raise ValueError(f"{kind} asset binding requires a non-empty uri")
    missing: list[str] = []
    for key, label in (("license_id", "licence identifier"), ("provenance", "asset provenance")):
        if not str(raw.get(key, "")).strip():
            missing.append(label)
    for key, label in (("import_verified", "engine import verification"), ("scale_verified", "unit/scale verification")):
        if raw.get(key) is not True:
            missing.append(label)
    if kind == "worker":
        if not str(raw.get("skeleton_id", "")).strip():
            missing.append("skeleton/rig identifier")
        if raw.get("rig_verified") is not True:
            missing.append("humanoid rig validation")
        if not str(raw.get("vest_material_slot", "")).strip():
            missing.append("reflective-vest material slot")
        ppe_items = {str(x).strip().lower() for x in raw.get("ppe_items", [])}
        for item in required_ppe or []:
            if item.lower() not in ppe_items:
                missing.append(f"PPE asset layer: {item}")
    elif kind == "machine":
        if raw.get("kinematics_verified") is not True:
            missing.append("machine kinematics validation")
        if raw.get("collision_verified") is not True:
            missing.append("machine collision-envelope validation")
    elif kind == "prop":
        if raw.get("interaction_verified") is not True:
            missing.append("prop interaction/assembly validation")
    else:
        raise ValueError(f"Unsupported asset binding kind: {kind}")
    return {
        "asset_uri": uri,
        "asset_status": "verified" if not missing else "reference_unverified",
        "asset_validation": {
            "kind": kind, "license_id": raw.get("license_id"),
            "provenance": raw.get("provenance"),
            "unit": raw.get("unit", "not_recorded"),
            "skeleton_id": raw.get("skeleton_id"),
            "missing_requirements": missing
        }
    }

def _playbook(event: Mapping[str, Any], playbooks: list[dict[str, Any]]) -> dict[str, Any]:
    text = f"{event.get('phase', '')} {event.get('action', '')}".lower().replace("-", " ").replace("_", " ")
    for item in playbooks:
        if item["id"] == "general_construction":
            continue
        if any(str(term).lower() in text for term in item.get("match_any", [])):
            return item
    return next((x for x in playbooks if x["id"] == "general_construction"), playbooks[0])



def _concrete_method_choreography(method_id: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Method-specific beats prevent a selected machine from producing generic pump animation."""
    common_safety = ["Follow the reviewed project method statement and the actual site route.",
                     "Do not animate a machine or worker outside its assigned safe operating zone."]
    templates: dict[str, tuple[list[tuple[str, float, float, str, list[str], list[str]]], list[tuple[str, int, str, str, float, float]]]] = {
        "mixer_headpan": (
            [
                ("Batch concrete at the ground-level site mixer", 0.00, 0.18, "load_mix_and_discharge_site_mixer", ["concrete_mixer_operator"], ["site_concrete_mixer", "cement_bags", "aggregate"]),
                ("Fill and stage head pans at the loading point", 0.18, 0.34, "fill_and_stage_head_pans", ["general_labourer", "concrete_mixer_operator"], ["head_pan", "mixing_tray"]),
                ("Carry head pans using the reviewed scaffold access route", 0.34, 0.68, "carry_head_pans_on_scaffold_access", ["general_labourer"], ["head_pan", "scaffold_system"]),
                ("Discharge, place and compact the concrete", 0.68, 0.86, "discharge_concrete_and_use_immersion_vibrator", ["general_labourer", "concrete_vibrator_operator"], ["head_pan", "concrete_vibrator", "wet_concrete"]),
                ("Screed, finish and inspect the pour", 0.86, 1.00, "screed_finish_and_inspect_concrete", ["concrete_finisher", "quality_inspector"], ["screed", "float", "inspection_sheet"])
            ],
            [
                ("site_wide",24,"mixer, scaffold and active pour","slow crane reveal",0.00,0.18),
                ("mixer_detail",50,"site mixer drum and discharge","short push-in",0.18,0.34),
                ("headpan_tracking",35,"workers carrying head pans on scaffold access","parallel tracking shot",0.34,0.68),
                ("vibration_macro",85,"poker vibrator consolidating concrete","macro tracking shot",0.68,0.86),
                ("finishing_low_track",50,"screed team and wet surface","low lateral dolly",0.86,1.00)
            ]),
        "mixer_wheelbarrow": (
            [
                ("Batch concrete at the site mixer",0.00,0.22,"load_mix_and_discharge_site_mixer",["concrete_mixer_operator"],["site_concrete_mixer"]),
                ("Load and wheel concrete to the pour area",0.22,0.62,"load_and_push_wheelbarrow",["general_labourer"],["wheelbarrow","wet_concrete"]),
                ("Discharge and compact the concrete",0.62,0.84,"discharge_and_vibrate_concrete",["general_labourer","concrete_vibrator_operator"],["concrete_vibrator"]),
                ("Screed, finish and inspect",0.84,1.00,"screed_finish_and_inspect_concrete",["concrete_finisher","quality_inspector"],["screed","float"])
            ],
            [
                ("site_wide",24,"mixer and wheelbarrow route","crane reveal",0.00,0.22),
                ("wheelbarrow_track",35,"loaded wheelbarrow moving along access route","low tracking shot",0.22,0.62),
                ("vibration_detail",85,"concrete consolidation","macro push",0.62,0.84),
                ("finish_reveal",50,"finished concrete surface","slow dolly",0.84,1.00)
            ]),
        "mixer_dumper": (
            [
                ("Batch and discharge concrete into the dumper",0.00,0.22,"load_dumper_at_site_mixer",["concrete_mixer_operator","machine_operator"],["site_concrete_mixer","dumper"]),
                ("Drive and tip the dumper at the workface",0.22,0.62,"drive_and_tip_dumper",["machine_operator","general_labourer"],["dumper"]),
                ("Place and compact concrete",0.62,0.84,"place_and_vibrate_concrete",["general_labourer","concrete_vibrator_operator"],["concrete_vibrator"]),
                ("Screed and inspect the pour",0.84,1.00,"screed_finish_and_inspect_concrete",["concrete_finisher","quality_inspector"],["screed","float"])
            ],
            [
                ("site_wide",24,"mixer, dumper and pour zone","crane reveal",0.00,0.22),
                ("dumper_tracking",35,"dumper travel and tipping","follow tracking shot",0.22,0.62),
                ("compaction_detail",85,"vibrator insertion and concrete","macro tracking shot",0.62,0.84),
                ("finish_reveal",50,"screed crew","low dolly",0.84,1.00)
            ]),
        "mixer_crane_skip": (
            [
                ("Batch and discharge concrete into the skip",0.00,0.18,"load_crane_skip_at_site_mixer",["concrete_mixer_operator","general_labourer"],["site_concrete_mixer","skip_bucket"]),
                ("Attach and inspect the skip and rigging",0.18,0.32,"rig_and_check_skip_bucket",["rigger_banksman"],["skip_bucket","certified_rigging"]),
                ("Hoist, slew and land the skip at the workface",0.32,0.68,"crane_hoist_and_land_skip",["crane_operator","rigger_banksman"],["tower_crane","skip_bucket","tag_line"]),
                ("Discharge and compact concrete",0.68,0.86,"discharge_and_vibrate_concrete",["general_labourer","concrete_vibrator_operator"],["concrete_vibrator"]),
                ("Screed, finish and inspect",0.86,1.00,"screed_finish_and_inspect_concrete",["concrete_finisher","quality_inspector"],["screed","float"])
            ],
            [
                ("crane_establishing",24,"crane, skip and construction bay","crane follow",0.00,0.18),
                ("rigging_detail",85,"skip lifting points and rigging","telephoto detail",0.18,0.32),
                ("skip_lift",50,"skip travel to floor workface","crane-mounted follow",0.32,0.68),
                ("concrete_discharge",35,"skip discharge and vibrator team","tracking shot",0.68,0.86),
                ("finish_reveal",50,"finishing crew","slow dolly",0.86,1.00)
            ]),
        "boom_pump": (
            [
                ("Position and stabilise the concrete pump",0.00,0.18,"position_and_stabilise_concrete_pump",["pump_operator","foreman"],["concrete_pump","stabiliser_pads"]),
                ("Deploy boom and place concrete through hose",0.18,0.68,"deploy_boom_and_place_concrete",["pump_operator","general_labourer"],["concrete_pump","pump_hose"]),
                ("Compact concrete at the placement zone",0.68,0.84,"vibrate_concrete",["concrete_vibrator_operator"],["concrete_vibrator"]),
                ("Screed, finish and inspect",0.84,1.00,"screed_finish_and_inspect_concrete",["concrete_finisher","quality_inspector"],["screed","float"])
            ],
            [
                ("pump_site_wide",24,"pump vehicle, boom and workface","crane reveal",0.00,0.18),
                ("boom_tracking",35,"boom articulation and hose at workface","boom follow",0.18,0.68),
                ("vibration_detail",85,"concrete consolidation","macro push",0.68,0.84),
                ("finish_reveal",50,"finishing crew","low dolly",0.84,1.00)
            ]),
        "mixer_material_hoist": (
            [
                ("Batch concrete at ground-level mixer",0.00,0.18,"load_mix_and_discharge_site_mixer",["concrete_mixer_operator"],["site_concrete_mixer"]),
                ("Load the rated skip or hoist bucket",0.18,0.34,"fill_material_hoist_carriage",["general_labourer","machine_operator"],["material_hoist","skip_bucket"]),
                ("Raise and land the material hoist carriage",0.34,0.66,"raise_and_land_material_hoist",["machine_operator","general_labourer"],["material_hoist"]),
                ("Discharge and compact concrete",0.66,0.86,"discharge_and_vibrate_concrete",["general_labourer","concrete_vibrator_operator"],["concrete_vibrator"]),
                ("Screed, finish and inspect",0.86,1.00,"screed_finish_and_inspect_concrete",["concrete_finisher","quality_inspector"],["screed","float"])
            ],
            [
                ("hoist_site_wide",24,"mixer, hoist and scaffold","crane reveal",0.00,0.18),
                ("skip_loading_detail",50,"material skip being loaded","push-in",0.18,0.34),
                ("hoist_tracking",35,"carriage moving up hoist mast","vertical tracking shot",0.34,0.66),
                ("concrete_vibration",85,"compaction at workface","macro",0.66,0.86),
                ("finish_reveal",50,"finishing crew","slow dolly",0.86,1.00)
            ])
    }
    selected = templates.get(str(method_id))
    if not selected:
        return None
    beats, shots = selected
    beat_rows = [{
        "label": label, "start_fraction": start, "end_fraction": end,
        "animation_intent": intent, "actor_roles": roles, "prop_tags": props,
        "safety_constraints": common_safety
    } for label, start, end, intent, roles, props in beats]
    shot_rows = [{
        "shot_type": kind, "lens_mm": lens, "framing": framing, "camera_move": move,
        "start_fraction": start, "end_fraction": end
    } for kind, lens, framing, move, start, end in shots]
    return beat_rows, shot_rows

def build_cinematic_manifest(*, schedule: Mapping[str, Any], elements: list[Mapping[str, Any]],
                              project_name: str, library_path: str | Path | None = None,
                              worker_assets: Mapping[str, Any] | None = None,
                              machine_assets: Mapping[str, Any] | None = None,
                              prop_assets: Mapping[str, Any] | None = None,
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
    prop_assets = dict(prop_assets or {})
    event_machine_profiles = dict(event_machine_profiles or {})
    resource_plan = dict(resource_plan or {})
    allocations = resource_plan.get("event_allocations", {})
    vest_colours = dict(resource_plan.get("worker_vest_colours", {}))
    site_setup = dict(resource_plan.get("site_equipment_setup", {}))
    site_machine_ids = set(site_setup.get("machine_profile_ids", []))
    site_shared_ids = set(site_setup.get("shared_equipment", []))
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
        if element and element["spawnable_binding_status"] != "ready":
            for binding_issue in element["spawnable_binding_issues"] or ["O3DE .spawnable asset and verified world transform are not supplied."]:
                issues.append({"code": "o3de_spawnable_binding_not_ready", "event_id": event_id,
                               "message": f"{element_id}: {binding_issue}"})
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
            binding = _asset_binding(worker_assets.get(role_id), kind="worker", required_ppe=role["ppe"])
            actors[key] = {"request_id": key, "event_id": event_id, "role_id": role_id,
                           "role_name": role["name"], "headcount": int(crew_map[role_id]),
                           **binding,
                           "clothing": role["clothing"], "ppe": role["ppe"], "vest_colour": vest,
                           "character_build_notes": role["character_build_notes"],
                           "rig_requirements": role["rig_requirements"]}
        if resource_plan:
            # A resource plan is authoritative. Do not leak old demo/example
            # machine bindings (e.g. a pump) into a newly selected head-pan plan.
            requested_machines = list(event.get("machine_profile_ids", [])) + list(allocation.get("machine_profile_ids", []))
        else:
            requested_machines = list(event_machine_profiles.get(event_id, [])) + list(event.get("machine_profile_ids", []))
        explicit_machines = list(dict.fromkeys(requested_machines))
        for machine_id in explicit_machines:
            if machine_id not in machines:
                raise ValueError(f"Unknown machine profile mapped to {event_id}: {machine_id}")
            machine = machines[machine_id]
            is_site_machine = machine_id in site_machine_ids
            resource_id = event.get("resource_id")
            key = f"site:{machine_id}:{machine_id}" if is_site_machine else (
                f"resource:{resource_id}:{machine_id}" if resource_id else f"event:{event_id}:{machine_id}"
            )
            if key not in equipment:
                binding = _asset_binding(machine_assets.get(machine_id), kind="machine")
                equipment[key] = {"request_id": key,
                                  "event_id": "SITE_SETUP" if is_site_machine else event_id,
                                  "event_ids": [], "site_setup": is_site_machine,
                                  "resource_id": resource_id,
                                  "machine_profile_id": machine_id, **binding,
                                  "quantity": int(resource_plan.get("equipment_capacity", {}).get(machine_id, 1)),
                                  "moving_parts": machine["moving_parts"], "safe_operating_zone": machine["safe_operating_zone"]}
            equipment[key]["event_ids"].append(event_id)
            if is_site_machine:
                equipment[key]["event_id"] = "SITE_SETUP"
                equipment[key]["site_setup"] = True
        method_id = allocation.get("method_id", event.get("method_id"))
        method_choreography = _concrete_method_choreography(method_id) if playbook["id"] == "concrete_placement" else None
        source_beats = method_choreography[0] if method_choreography else playbook.get("beats", [])
        source_shots = method_choreography[1] if method_choreography else playbook.get("camera_shots", [])
        beat_rows = []
        for bi, beat in enumerate(source_beats):
            a, b = float(beat["start_fraction"]), float(beat["end_fraction"])
            if not (0 <= a < b <= 1):
                raise ValueError(f"Invalid beat time window in playbook {playbook['id']}")
            time_range = [round(start + (end - start) * a, 4), round(start + (end - start) * b, 4)] if timed else None
            requested_roles = list(beat.get("actor_roles", role_ids))
            beat_roles = [role_id for role_id in requested_roles if role_id in role_ids]
            if resource_plan and not beat_roles:
                beat_roles = role_ids[:1]
            beat_rows.append({"beat_id": f"{event_id}:beat:{bi+1}", "label": beat["label"],
                              "actor_roles": beat_roles, "animation_intent": beat["animation_intent"],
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
                      "shared_equipment": list(dict.fromkeys(list(event.get("shared_equipment", [])) +
                                                                  list(allocation.get("shared_equipment", [])))),
                      "safety_constraints": playbook.get("safety_constraints", [])})
        for si, shot in enumerate(source_shots):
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

    for machine_id in site_setup.get("machine_profile_ids", []):
        if machine_id not in machines:
            raise ValueError(f"Unknown site equipment machine profile: {machine_id}")
        machine = machines[machine_id]
        key = f"site:{machine_id}:{machine_id}"
        if key not in equipment:
            binding = _asset_binding(machine_assets.get(machine_id), kind="machine")
            equipment[key] = {
                "request_id": key, "event_id": "SITE_SETUP", "event_ids": [], "site_setup": True,
                "resource_id": None, "machine_profile_id": machine_id, **binding,
                "quantity": int(resource_plan.get("equipment_capacity", {}).get(machine_id, 1)),
                "moving_parts": machine["moving_parts"],
                "safe_operating_zone": machine["safe_operating_zone"]
            }
        else:
            equipment[key]["event_id"] = "SITE_SETUP"
            equipment[key]["site_setup"] = True
    shared_equipment: dict[str, dict[str, Any]] = {}
    shared_ids = list(site_setup.get("shared_equipment", []))
    for clip in clips:
        shared_ids.extend(clip.get("shared_equipment", []))
        for shared_id in clip.get("shared_equipment", []):
            if shared_id not in shared_equipment:
                binding = _asset_binding(prop_assets.get(shared_id), kind="prop")
                shared_equipment[shared_id] = {
                    "shared_equipment_id": shared_id, "event_ids": [],
                    "site_setup": shared_id in site_shared_ids, **binding,
                    "quantity": int(resource_plan.get("equipment_capacity", {}).get(shared_id, 1))
                }
            entry = shared_equipment[shared_id]
            entry["event_ids"].append(clip["event_id"])
            if shared_id in site_shared_ids:
                entry["site_setup"] = True
    for shared_id in dict.fromkeys(shared_ids):
        if shared_id not in shared_equipment:
            binding = _asset_binding(prop_assets.get(shared_id), kind="prop")
            shared_equipment[shared_id] = {
                "shared_equipment_id": shared_id, "event_ids": [],
                "site_setup": shared_id in site_shared_ids, **binding,
                "quantity": int(resource_plan.get("equipment_capacity", {}).get(shared_id, 1))
            }
    for prop_id in prop_assets:
        if prop_id not in shared_equipment:
            raise ValueError(f"Unknown or unused shared-equipment asset key: {prop_id}")
    for role_id in worker_assets:
        if role_id not in roles:
            raise ValueError(f"Unknown worker role asset key: {role_id}")
    for machine_id in machine_assets:
        if machine_id not in machines:
            raise ValueError(f"Unknown machine asset key: {machine_id}")
    missing_assets = [x["request_id"] for x in actors.values() if x["asset_status"] == "asset_required"] + [x["request_id"] for x in equipment.values() if x["asset_status"] == "asset_required"]
    missing_assets += [x["shared_equipment_id"] for x in shared_equipment.values() if x["asset_status"] == "asset_required"]
    unverified_assets = [x["request_id"] for x in actors.values() if x["asset_status"] == "reference_unverified"] + [x["request_id"] for x in equipment.values() if x["asset_status"] == "reference_unverified"] + [x["shared_equipment_id"] for x in shared_equipment.values() if x["asset_status"] == "reference_unverified"]
    if missing_assets:
        issues.append({"code": "visual_assets_unbound", "event_id": "", "message": f"{len(missing_assets)} character, machine or prop asset references are not assigned."})
    if unverified_assets:
        issues.append({"code": "visual_assets_unverified", "event_id": "", "message": "Supplied asset references lack complete provenance, licence, import, scale, rig, PPE, kinematic or interaction verification."})
    return {
        "schema": SCHEMA,
        "project": {"name": name, "schedule_id": schedule_id, "schedule_status": schedule.get("status"), "makespan_hours": schedule.get("makespan_hours")},
        "engine_target": {"name": "O3DE", "integration_mode": "renderer-neutral ASTER scene manifest; engine runtime bridge still required"},
        "coordinate_system": {"source_units": "millimetres", "runtime_units": "metres", "axis_transform": "explicit_project_transform_required"},
        "elements": parsed, "construction_events": clips, "worker_actor_requests": list(actors.values()),
        "o3de_scene_binding": {
            "status": "elements_spawnable_ready" if all(x["spawnable_binding_status"] == "ready" for x in parsed) and bool(parsed) else "element_spawnables_pending",
            "spawnable_element_count": sum(x["spawnable_binding_status"] == "ready" for x in parsed),
            "element_count": len(parsed),
            "spawn_policy": "spawn only explicitly verified .spawnable assets with verified project-space transforms; keep hidden until linked construction activity becomes visible",
            "not_a_generic_glb_loader": True
        },
        "workforce_plan": {"crew_capacity": resource_plan.get("crew_capacity", {}),
                           "vest_colours": vest_colours, "allocation_source": "resource_plan" if resource_plan else "single-role visual fallback"},
        "equipment_strategy": {"equipment_capacity": resource_plan.get("equipment_capacity", {}),
                               "selected_methods": resource_plan.get("selected_methods", {}),
                               "cost_estimate": resource_plan.get("cost_estimate", {}),
                               "economy_status": resource_plan.get("economy_status", "not_evaluated")},
        "machine_asset_requests": list(equipment.values()),
        "shared_equipment_asset_requests": list(shared_equipment.values()),
        "site_equipment_setup": site_setup,
        "camera_shots": shots,
        "render_profile": {"renderer": "Atom PBR", "required_gems": ["Atom", "Maestro", "EMotionFX", "Camera", "PhysX5"],
                           "optional_gems": ["MotionMatching", "NvCloth", "OpenParticleSystem", "SkyAtmosphere"],
                           "resolution": list(resolution), "frames_per_second": fps,
                           "capture": "deterministic_frame_sequence_then_video_mux",
                           "cinematography": {"shutter_degrees": 180, "exposure": "physically_based", "depth_of_field": "shot_specific", "colour_management": "consistent_project_colour_pipeline"},
                           "performance_note": "4K/24 is a render target, not a real-time performance guarantee."},
        "validation": {"status": "ready_for_scene_assembly" if not issues else "scene_assembly_requires_review", "issues": issues,
                       "unbound_asset_count": len(missing_assets), "unverified_asset_count": len(unverified_assets),
                       "verified_asset_count": sum(x["asset_status"] == "verified" for x in list(actors.values()) + list(equipment.values()) + list(shared_equipment.values())),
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
