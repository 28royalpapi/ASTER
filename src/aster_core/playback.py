"""Deterministic time-scrub evaluator for ASTER's 4D cinematic manifest."""
from __future__ import annotations
import math
from typing import Any, Mapping


def _time_range(raw: Any, label: str) -> tuple[float, float] | None:
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"{label} must be a two-item [start,end] range")
    start, end = float(raw[0]), float(raw[1])
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
        raise ValueError(f"{label} has invalid time values")
    return start, end


def _state(time_seconds: float, interval: tuple[float, float] | None) -> str:
    if interval is None:
        return "time_unknown"
    start, end = interval
    if start == end:
        return "instant" if math.isclose(time_seconds, start, abs_tol=1e-9) else ("completed" if time_seconds > end else "upcoming")
    if time_seconds < start:
        return "upcoming"
    if time_seconds >= end:
        return "completed"
    return "active"


def evaluate_playback_state(manifest: Mapping[str, Any], time_seconds: float) -> dict[str, Any]:
    """Return all scene entities that should be active at a deterministic time.

    Intervals are half-open [start, end). The same manifest/time pair always
    produces the same state; playback, pause and scrubbing are client clock
    concerns and must feed this evaluator the same simulation time.
    """
    if manifest.get("schema") != "aster.cinematic.scene.v1":
        raise ValueError("Unsupported ASTER cinematic manifest schema")
    try:
        time_seconds = float(time_seconds)
    except (TypeError, ValueError) as exc:
        raise ValueError("time_seconds must be numeric") from exc
    if not math.isfinite(time_seconds) or time_seconds < 0:
        raise ValueError("time_seconds must be finite and non-negative")
    profile = manifest.get("render_profile", {})
    fps = profile.get("frames_per_second", 24)
    if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0:
        raise ValueError("Manifest frames_per_second must be a positive integer")

    events_out: list[dict[str, Any]] = []
    active_ids: set[str] = set()
    completed_ids: set[str] = set()
    upcoming_ids: set[str] = set()
    unresolved_ids: set[str] = set()
    active_element_ids: set[str] = set()
    for event in manifest.get("construction_events", []):
        event_id = str(event.get("event_id", ""))
        interval = _time_range(event.get("time_seconds"), f"{event_id}.time_seconds")
        status = _state(time_seconds, interval)
        if status in {"active", "instant"}:
            active_ids.add(event_id)
            if event.get("element_id"):
                active_element_ids.add(str(event["element_id"]))
        elif status == "completed":
            completed_ids.add(event_id)
        elif status == "upcoming":
            upcoming_ids.add(event_id)
        else:
            unresolved_ids.add(event_id)
        progress = None
        if interval and interval[1] > interval[0]:
            progress = min(1.0, max(0.0, (time_seconds - interval[0]) / (interval[1] - interval[0])))
        events_out.append({
            "event_id": event_id, "element_id": event.get("element_id"),
            "action": event.get("action"), "phase": event.get("phase"),
            "status": status, "progress": progress,
            "time_seconds": list(interval) if interval else None,
            "method_id": event.get("method_id"),
            "crew_assignments": event.get("crew_assignments", {}),
            "equipment_assignments": event.get("equipment_assignments", {})
        })

    active_beats: list[dict[str, Any]] = []
    for event in manifest.get("construction_events", []):
        event_id = str(event.get("event_id", ""))
        if event_id not in active_ids:
            continue
        for beat in event.get("beats", []):
            interval = _time_range(beat.get("time_seconds"), f"{beat.get('beat_id')}.time_seconds")
            if _state(time_seconds, interval) in {"active", "instant"}:
                active_beats.append({
                    "beat_id": beat.get("beat_id"), "event_id": event_id,
                    "label": beat.get("label"), "animation_intent": beat.get("animation_intent"),
                    "actor_roles": beat.get("actor_roles", []),
                    "interaction_target_element_id": beat.get("interaction_target_element_id"),
                    "prop_tags": beat.get("prop_tags", []),
                    "safety_constraints": beat.get("safety_constraints", [])
                })

    active_shots = []
    for shot in manifest.get("camera_shots", []):
        interval = _time_range(shot.get("time_seconds"), f"{shot.get('shot_id')}.time_seconds")
        if str(shot.get("event_id", "")) in active_ids and _state(time_seconds, interval) in {"active", "instant"}:
            active_shots.append(shot)

    # Workers are present only during the beats that actually assign their
    # trade. This prevents every crew member standing idle for the full task.
    roles_by_event: dict[str, set[str]] = {}
    beats_by_event: dict[str, list[str]] = {}
    for beat in active_beats:
        event_id = str(beat["event_id"])
        roles_by_event.setdefault(event_id, set()).update(str(x) for x in beat.get("actor_roles", []))
        beats_by_event.setdefault(event_id, []).append(str(beat.get("beat_id", "")))
    active_workers = []
    for actor in manifest.get("worker_actor_requests", []):
        event_id, role_id = str(actor.get("event_id", "")), str(actor.get("role_id", ""))
        if event_id in active_ids and role_id in roles_by_event.get(event_id, set()):
            active_workers.append({**actor, "active_beat_ids": beats_by_event.get(event_id, [])})
    active_machines = [
        x for x in manifest.get("machine_asset_requests", [])
        if x.get("site_setup") is True or x.get("event_id") == "SITE_SETUP"
        or any(event_id in active_ids for event_id in x.get("event_ids", []))
    ]
    active_props = [
        x for x in manifest.get("shared_equipment_asset_requests", [])
        if x.get("site_setup") is True or not x.get("event_ids")
        or any(event_id in active_ids for event_id in x.get("event_ids", []))
    ]

    element_ids = {str(x.get("element_id")) for x in manifest.get("elements", [])}
    event_states_by_element: dict[str, list[str]] = {x: [] for x in element_ids}
    for item in events_out:
        element_id = item.get("element_id")
        if element_id in event_states_by_element:
            event_states_by_element[element_id].append(item["status"])
    element_states = []
    for element_id in sorted(element_ids):
        linked = [x for x in events_out if x.get("element_id") == element_id]
        states = [x["status"] for x in linked]
        if "active" in states or "instant" in states:
            state = "active_construction"
        elif linked and all(x == "completed" for x in states):
            state = "all_linked_activities_completed"
        elif "time_unknown" in states:
            state = "time_unresolved"
        else:
            state = "awaiting_linked_activity"
        # Each linked task contributes an equal share of this element's
        # construction progress. Unknown event timing makes progress unknown.
        if not linked:
            progress = 1.0
        elif any(x == "time_unknown" for x in states):
            progress = None
        else:
            fractions = [(1.0 if x["status"] == "completed" else
                          (float(x["progress"]) if x["progress"] is not None else 0.0))
                         for x in linked]
            progress = round(sum(fractions) / len(fractions), 6)
        element_states.append({"element_id": element_id, "state": state,
                               "construction_progress": progress,
                               "visible": bool(not linked or any(x in {"active", "completed"} for x in states)),
                               "active_event_ids": [x["event_id"] for x in linked if x["status"] in {"active", "instant"}]})

    renderable_workers = [x for x in active_workers if x.get("asset_status") == "verified" and x.get("asset_uri")]
    renderable_machines = [x for x in active_machines if x.get("asset_status") == "verified" and x.get("asset_uri")]
    renderable_props = [x for x in active_props if x.get("asset_status") == "verified" and x.get("asset_uri")]
    validation = manifest.get("validation", {})
    render_gate_ready = validation.get("status") == "ready_for_scene_assembly"
    return {
        "schema": "aster.playback-state.v1",
        "simulation_time_seconds": time_seconds,
        "frame_index": math.floor(time_seconds * fps + 1e-9),
        "frames_per_second": fps,
        "active_event_ids": sorted(active_ids),
        "completed_event_ids": sorted(completed_ids),
        "upcoming_event_ids": sorted(upcoming_ids),
        "unresolved_event_ids": sorted(unresolved_ids),
        "events": events_out,
        "active_beats": active_beats,
        "active_camera_shots": active_shots,
        "current_camera_shot": active_shots[0] if active_shots else None,
        "active_workers": active_workers,
        "active_machines": active_machines,
        "active_shared_equipment": active_props,
        "renderable_workers": renderable_workers,
        "renderable_machines": renderable_machines,
        "renderable_shared_equipment": renderable_props,
        "render_gate": {
            "ready_for_scene_assembly": render_gate_ready,
            "render_blocked_for_final_output": not render_gate_ready,
            "validation_status": validation.get("status", "missing_validation"),
            "issues": validation.get("issues", [])
        },
        "active_element_ids": sorted(active_element_ids),
        "element_states": element_states,
        "determinism": "same_manifest_and_simulation_time_produce_same_state",
        "engineering_approval": "not_provided_by_playback"
    }
