import pytest
from aster_core.playback import evaluate_playback_state


def manifest():
    return {
      "schema":"aster.cinematic.scene.v1",
      "render_profile":{"frames_per_second":24},
      "elements":[{"element_id":"COL-01"},{"element_id":"SLAB-01"}],
      "construction_events":[
        {"event_id":"A","element_id":"COL-01","action":"Fix reinforcement",
         "time_seconds":[0,10],"beats":[{"beat_id":"A:1","label":"Tie bars","animation_intent":"tie_bars",
           "time_seconds":[2,8],"actor_roles":["steel_fixer"],"interaction_target_element_id":"COL-01"}]},
        {"event_id":"B","element_id":"SLAB-01","action":"Pour concrete",
         "time_seconds":[10,20],"beats":[{"beat_id":"B:1","label":"Place concrete","animation_intent":"place",
           "time_seconds":[10,20],"actor_roles":["concrete_finisher"],"interaction_target_element_id":"SLAB-01"}]},
        {"event_id":"UNKNOWN","element_id":"SLAB-01","action":"Cure until accepted",
         "time_seconds":None,"beats":[]}
      ],
      "camera_shots":[
        {"shot_id":"A:wide","event_id":"A","time_seconds":[0,8],"shot_type":"wide"},
        {"shot_id":"B:wide","event_id":"B","time_seconds":[10,20],"shot_type":"wide"}
      ],
      "worker_actor_requests":[
        {"request_id":"A:steel_fixer","event_id":"A","role_id":"steel_fixer","headcount":3},
        {"request_id":"B:finisher","event_id":"B","role_id":"concrete_finisher","headcount":1}
      ],
      "machine_asset_requests":[
        {"request_id":"site:scaffold","event_id":"SITE_SETUP","event_ids":[],"machine_profile_id":"scaffold_system"},
        {"request_id":"mixer","event_id":"B","event_ids":["B"],"machine_profile_id":"site_concrete_mixer"}
      ],
      "shared_equipment_asset_requests":[
        {"shared_equipment_id":"scaffold_access","event_ids":[]},
        {"shared_equipment_id":"head_pan","event_ids":["B"]}
      ]
    }


def test_exact_time_scrub_activates_only_matching_event_people_and_machines():
    state=evaluate_playback_state(manifest(),5)
    assert state["active_event_ids"]==["A"]
    assert state["frame_index"]==120
    assert [x["role_id"] for x in state["active_workers"]]==["steel_fixer"]
    assert {x["machine_profile_id"] for x in state["active_machines"]}=={"scaffold_system"}
    assert [x["beat_id"] for x in state["active_beats"]]==["A:1"]
    assert [x["shot_id"] for x in state["active_camera_shots"]]==["A:wide"]
    assert state["active_element_ids"]==["COL-01"]


def test_event_intervals_are_half_open_at_activity_boundary():
    state=evaluate_playback_state(manifest(),10)
    assert state["completed_event_ids"]==["A"]
    assert state["active_event_ids"]==["B"]
    assert [x["role_id"] for x in state["active_workers"]]==["concrete_finisher"]
    assert "head_pan" in [x["shared_equipment_id"] for x in state["active_shared_equipment"]]


def test_unknown_duration_stays_unresolved_during_scrubbing():
    state=evaluate_playback_state(manifest(),100)
    assert state["unresolved_event_ids"]==["UNKNOWN"]
    assert "UNKNOWN" not in state["completed_event_ids"]


def test_same_time_and_manifest_produce_identical_playback_state():
    m=manifest()
    assert evaluate_playback_state(m,4.25)==evaluate_playback_state(m,4.25)


@pytest.mark.parametrize("t",[-1,float("nan"),float("inf")])
def test_invalid_simulation_times_are_rejected(t):
    with pytest.raises(ValueError):
        evaluate_playback_state(manifest(),t)


def test_unrecognised_manifest_schema_is_rejected():
    with pytest.raises(ValueError,match="Unsupported"):
        evaluate_playback_state({"schema":"other"},0)


def test_workers_only_appear_during_their_assigned_animation_beats():
    m=manifest()
    before=evaluate_playback_state(m,1)
    during=evaluate_playback_state(m,5)
    after=evaluate_playback_state(m,9)
    assert before["active_workers"]==[]
    assert [x["role_id"] for x in during["active_workers"]]==["steel_fixer"]
    assert after["active_workers"]==[]


def test_element_construction_progress_and_visibility_follow_linked_events():
    m=manifest()
    before=evaluate_playback_state(m,0)
    during=evaluate_playback_state(m,5)
    after=evaluate_playback_state(m,20)
    states=lambda result:{x["element_id"]:x for x in result["element_states"]}
    assert states(before)["COL-01"]["construction_progress"]==0
    assert states(during)["COL-01"]["construction_progress"]==0.5
    assert states(after)["COL-01"]["construction_progress"]==1
    assert states(after)["COL-01"]["visible"] is True
    assert states(during)["SLAB-01"]["construction_progress"] is None


def test_current_camera_is_selected_from_active_shot_only():
    m=manifest()
    assert evaluate_playback_state(m,5)["current_camera_shot"]["shot_id"]=="A:wide"
    assert evaluate_playback_state(m,9)["current_camera_shot"] is None
