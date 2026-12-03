import json
from pathlib import Path

from aster_core.cinematic import build_cinematic_manifest
from aster_core.playback import evaluate_playback_state
from aster_core.resource_planning import replan_schedule_with_resources


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def build_three_storey_headpan_scene():
    schedule_doc = load("three_storey_cinematic_schedule.json")
    element_doc = load("three_storey_cinematic_elements.json")
    asset_doc = load("three_storey_cinematic_assets.json")
    user_plan = load("three_storey_resource_plan.json")

    replanned = replan_schedule_with_resources(
        schedule=schedule_doc["schedule"],
        plan=user_plan,
    )
    manifest = build_cinematic_manifest(
        schedule=replanned["schedule"],
        elements=element_doc["elements"],
        project_name=schedule_doc["project"]["project_name"],
        output_profile=asset_doc["output_profile"],
        event_machine_profiles=asset_doc.get("event_machine_profiles", {}),
        resource_plan=replanned["resource_plan"],
    )
    return replanned, manifest


def test_three_storey_example_replans_and_selects_headpan_not_old_pump():
    replanned, manifest = build_three_storey_headpan_scene()
    assert replanned["schedule"]["status"] == "scheduled"
    assert replanned["schedule"]["makespan_hours"] is not None
    assert replanned["resource_plan"]["selected_methods"]["concrete_vertical_transport"] == "mixer_headpan"

    method_ids = {event["method_id"] for event in replanned["schedule"]["events"]}
    assert "mixer_headpan" in method_ids
    assert "mixer_crane_skip" not in method_ids

    machine_ids = {item["machine_profile_id"] for item in manifest["machine_asset_requests"]}
    assert "site_concrete_mixer" in machine_ids
    assert "concrete_vibrator" in machine_ids
    assert "scaffold_system" in machine_ids
    assert "concrete_pump" not in machine_ids
    assert "transit_mixer" not in machine_ids
    assert "tower_crane" not in machine_ids


def test_site_scaffold_mixer_and_headpan_kit_stay_visible_between_activities():
    _, manifest = build_three_storey_headpan_scene()
    machine_requests = {x["machine_profile_id"]: x for x in manifest["machine_asset_requests"]}
    assert machine_requests["scaffold_system"]["site_setup"] is True
    assert machine_requests["site_concrete_mixer"]["site_setup"] is True
    assert machine_requests["concrete_vibrator"]["site_setup"] is True

    props = {x["shared_equipment_id"]: x for x in manifest["shared_equipment_asset_requests"]}
    assert props["tube_scaffold"]["site_setup"] is True
    assert props["head_pan_set"]["site_setup"] is True

    first_event = next(x for x in manifest["construction_events"] if x["event_id"] == "FOUND-EXCAVATE")
    state = evaluate_playback_state(manifest, first_event["time_seconds"][0] + 1.0)
    active_machine_ids = {x["machine_profile_id"] for x in state["active_machines"]}
    assert {"scaffold_system", "site_concrete_mixer", "concrete_vibrator"} <= active_machine_ids
    active_props = {x["shared_equipment_id"] for x in state["active_shared_equipment"]}
    assert {"tube_scaffold", "head_pan_set"} <= active_props


def test_headpan_crew_count_and_visual_roles_follow_resource_plan():
    replanned, manifest = build_three_storey_headpan_scene()
    event = next(x for x in replanned["schedule"]["events"] if x["event_id"] == "GF-COL-POUR")
    assert event["crew_assignments"]["general_labourer"] == 4
    assert event["crew_assignments"]["concrete_mixer_operator"] == 1
    assert event["resource_id"] is None  # old pump-01 assignment was replaced by head-pan method

    actors = {x["role_id"]: x for x in manifest["worker_actor_requests"] if x["event_id"] == "GF-COL-POUR"}
    assert actors["general_labourer"]["headcount"] == 4
    assert actors["general_labourer"]["vest_colour"]["name"] == "Slate grey"
    assert actors["concrete_mixer_operator"]["headcount"] == 1
    clip = next(x for x in manifest["construction_events"] if x["event_id"] == "GF-COL-POUR")
    assert clip["method_id"] == "mixer_headpan"
    assert any("head pans" in beat["label"].lower() for beat in clip["beats"])


def test_three_storey_example_still_blocks_final_render_for_placeholder_assets():
    _, manifest = build_three_storey_headpan_scene()
    assert manifest["validation"]["status"] == "scene_assembly_requires_review"
    assert manifest["validation"]["engineering_approval"] == "not_provided_by_cinematic_manifest"
    state = evaluate_playback_state(manifest, 0)
    assert state["render_gate"]["render_blocked_for_final_output"] is True
    assert state["renderable_workers"] == []
