import json
from pathlib import Path
import pytest
from aster_core.cinematic import build_cinematic_manifest, load_workflow_schedule
from aster_core.cinematic_cli import main

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/aster_core/data/cinematic_library_v1.json"

def ev(i, element, action, start=0, end=1, deps=()):
    return {"event_id":i,"element_id":element,"phase":"assembly","action":action,
            "start_offset_hours":start,"end_offset_hours":end,
            "duration_hours":None if start is None or end is None else end-start,
            "prerequisites":list(deps),
            "schedule_status":"scheduled" if start is not None and end is not None else "start_unknown"}

def element(**kw):
    d={"element_id":"COL-01","kind":"rc_column","geometry_uri":"project://column.glb",
       "geometry_status":"engineering_reviewed","geometry_asset_verified":True,
       "reinforcement_geometry_uri":"project://column-rebar.glb",
       "reinforcement_status":"engineering_reviewed","reinforcement_asset_verified":True,
       "spawnable_asset_uri":"project://o3de/column.spawnable","spawnable_asset_verified":True,
       "spawnable_root_entity_index":0,"spawnable_root_entity_index_verified":True,
       "spawn_transform":{"translation_m":[0,0,0],"rotation_quaternion_xyzw":[0,0,0,1],
                          "scale":[1,1,1],"verified":True,"coordinate_basis":"project_world"},
       "bounds_mm":[0,0,0,300,300,3000],"source_references":["S-201:p2"]}
    d.update(kw)
    return d

def test_rebar_manifest_roles_ppe_camera_and_frames():
    m=build_cinematic_manifest(schedule={"schedule_id":"demo","status":"scheduled",
      "events":[ev("REBAR","COL-01","Install reinforcement bars, links and ties")]},
      elements=[element()],project_name="Demo",library_path=LIB)
    clip=m["construction_events"][0]
    assert clip["visual_state"]=="ready" and clip["frame_range_exclusive"]==[0,86400]
    assert m["o3de_scene_binding"]["status"]=="elements_spawnable_ready"
    assert any(b["requires_reinforcement_geometry"] and b["reinforcement_geometry_uri"]=="project://column-rebar.glb" for b in clip["beats"])
    fixer=next(x for x in m["worker_actor_requests"] if x["role_id"]=="steel_fixer")
    assert "safety helmet" in fixer["ppe"] and "cut-resistant gloves" in fixer["ppe"]
    assert m["render_profile"]["resolution"]==[3840,2160]
    assert len(m["camera_shots"])>=3

def test_geometry_and_rebar_evidence_fail_closed():
    m=build_cinematic_manifest(schedule={"schedule_id":"demo","status":"scheduled",
      "events":[ev("REBAR","COL-01","Place reinforcement")]},
      elements=[element(geometry_status="candidate",reinforcement_asset_verified=False)],
      project_name="Demo",library_path=LIB)
    codes={x["code"] for x in m["validation"]["issues"]}
    assert {"element_geometry_review_required","reinforcement_visual_evidence_missing"} <= codes
    assert m["construction_events"][0]["visual_state"]=="review_required"

def test_unknown_time_is_not_guessed():
    m=build_cinematic_manifest(schedule={"schedule_id":"demo","status":"partially_scheduled",
      "events":[ev("WAIT","COL-01","Inspect the works",None,None)]},
      elements=[element()],project_name="Demo",library_path=LIB)
    assert m["construction_events"][0]["time_seconds"] is None
    assert m["camera_shots"][0]["time_seconds"] is None
    assert "event_time_unknown" in {x["code"] for x in m["validation"]["issues"]}

def test_schedule_graph_rejects_missing_dependencies_and_cycles():
    with pytest.raises(ValueError,match="missing events"):
        build_cinematic_manifest(schedule={"schedule_id":"x","events":[ev("A","COL-01","work",deps=("B",))]},elements=[],project_name="x",library_path=LIB)
    a=ev("A","COL-01","work",deps=("B",))
    b=ev("B","COL-01","work",1,2,deps=("A",))
    with pytest.raises(ValueError,match="cycle"):
        build_cinematic_manifest(schedule={"schedule_id":"x","events":[a,b]},elements=[],project_name="x",library_path=LIB)

def test_machine_asset_requests_are_only_explicitly_bound():
    schedule={"schedule_id":"x","status":"scheduled","events":[ev("POUR","COL-01","Pump concrete into column")]}
    a=build_cinematic_manifest(schedule=schedule,elements=[element()],project_name="x",library_path=LIB)
    assert not a["machine_asset_requests"]
    b=build_cinematic_manifest(schedule=schedule,elements=[element()],project_name="x",library_path=LIB,
                               event_machine_profiles={"POUR":["concrete_pump"]})
    assert b["machine_asset_requests"][0]["machine_profile_id"]=="concrete_pump"
    assert b["machine_asset_requests"][0]["asset_status"]=="asset_required"

def test_render_profile_and_time_validation():
    with pytest.raises(ValueError,match="resolution"):
        build_cinematic_manifest(schedule={"schedule_id":"x","events":[]},elements=[],project_name="x",
                                 library_path=LIB,output_profile={"resolution":[0,2160]})
    with pytest.raises(ValueError,match="both time offsets"):
        build_cinematic_manifest(schedule={"schedule_id":"x","events":[ev("A","COL-01","work",0,None)]},
                                 elements=[],project_name="x",library_path=LIB)

def test_cli_and_workflow_loader(tmp_path,monkeypatch):
    wf=tmp_path/"workflow.json"
    wf.write_text(json.dumps({"project":{"project_name":"Three-storey demo"},
      "schedule":{"schedule_id":"demo","status":"scheduled","events":[ev("E","COL-01","Pump concrete into column")]}}))
    assert load_workflow_schedule(wf)[1]=="Three-storey demo"
    el=tmp_path/"elements.json"
    el.write_text(json.dumps({"elements":[element()]}))
    assets=tmp_path/"assets.json"
    assets.write_text(json.dumps({"event_machine_profiles":{"E":["concrete_pump"]}}))
    out=tmp_path/"scene.json"
    monkeypatch.setattr("sys.argv",["aster-cinematic","--workflow",str(wf),"--elements",str(el),
                                   "--assets",str(assets),"--output",str(out)])
    assert main()==2
    assert json.loads(out.read_text())["machine_asset_requests"][0]["machine_profile_id"]=="concrete_pump"


def test_headpan_method_drives_workers_vest_colour_scaffold_and_camera_beats():
    resource_plan={
      "crew_capacity":{"concrete_mixer_operator":1,"general_labourer":4,"concrete_finisher":1,
                       "concrete_vibrator_operator":1,"foreman":1},
      "equipment_capacity":{"site_concrete_mixer":1,"concrete_vibrator":1,"tube_scaffold":1,"head_pan_set":1},
      "worker_vest_colours":{"general_labourer":{"name":"Slate grey","hex":"#607D8B"}},
      "site_equipment_setup":{"shared_equipment":["tube_scaffold","head_pan_set"],
                              "machine_profile_ids":["scaffold_system"]},
      "event_allocations":{"POUR":{
        "crew":{"concrete_mixer_operator":1,"general_labourer":4,"concrete_finisher":1,
                "concrete_vibrator_operator":1,"foreman":1},
        "method_id":"mixer_headpan","method_name":"Site mixer + head-pan carrying",
        "machine_profile_ids":["site_concrete_mixer","concrete_vibrator"],
        "equipment":{"site_concrete_mixer":1,"concrete_vibrator":1}
      }}
    }
    m=build_cinematic_manifest(
      schedule={"schedule_id":"s","status":"scheduled","events":[ev("POUR","COL-01","Pump concrete into column")]},
      elements=[element(kind="reinforced_concrete_column")],project_name="Headpan demo",
      library_path=LIB,resource_plan=resource_plan)
    by_role={x["role_id"]:x for x in m["worker_actor_requests"]}
    assert by_role["general_labourer"]["headcount"]==4
    assert by_role["general_labourer"]["vest_colour"]["hex"]=="#607D8B"
    clip=m["construction_events"][0]
    carry=next(x for x in clip["beats"] if "head pans" in x["label"].lower())
    assert "general_labourer" in carry["actor_roles"]
    assert any(x["machine_profile_id"]=="scaffold_system" for x in m["machine_asset_requests"])
    assert "head_pan_set" in {x["shared_equipment_id"] for x in m["shared_equipment_asset_requests"]}


def test_surveyor_is_not_spawned_without_a_survey_or_setout_activity():
    resource_plan={"event_allocations":{"EXCAVATE":{
      "crew":{"excavator_operator":1,"general_labourer":1,"foreman":1},
      "method_id":None,"machine_profile_ids":[]}},
      "crew_capacity":{},"worker_vest_colours":{}}
    m=build_cinematic_manifest(
      schedule={"schedule_id":"s","status":"scheduled","events":[ev("EXCAVATE","COL-01","Excavate foundation formation")]},
      elements=[element()],project_name="No setout in programme",library_path=LIB,
      resource_plan=resource_plan)
    assert "surveyor" not in {x["role_id"] for x in m["worker_actor_requests"]}


def test_surveyor_is_spawned_for_an_explicit_setout_activity():
    resource_plan={"event_allocations":{"SETOUT":{
      "crew":{"surveyor":1,"site_engineer":1,"general_labourer":1},
      "method_id":"total_station_setout","machine_profile_ids":["total_station"]}},
      "crew_capacity":{},"worker_vest_colours":{}}
    m=build_cinematic_manifest(
      schedule={"schedule_id":"s","status":"scheduled","events":[ev("SETOUT","COL-01","Set out building grid and transfer levels")]},
      elements=[element()],project_name="Setout",library_path=LIB,
      resource_plan=resource_plan)
    assert "surveyor" in {x["role_id"] for x in m["worker_actor_requests"]}


def test_verified_worker_bindings_require_provenance_ppe_rig_and_enable_scene_assembly():
    lib=json.loads(LIB.read_text())
    roles={x["id"]:x for x in lib["worker_roles"]}
    assets={}
    for role_id in ["foreman","machine_operator"]:
        role=roles[role_id]
        assets[role_id]={
          "uri":f"project://actors/{role_id}.actor",
          "license_id":"CC0-1.0",
          "provenance":f"ASTER verified asset record for {role_id}",
          "import_verified":True,
          "scale_verified":True,
          "skeleton_id":"ASTER_HUMANOID_V1",
          "rig_verified":True,
          "vest_material_slot":"hi_vis_vest",
          "ppe_items":role["ppe"]
        }
    m=build_cinematic_manifest(
      schedule={"schedule_id":"demo","status":"scheduled",
        "events":[ev("WORK","COL-01","Review work package")]},
      elements=[element()],project_name="Verified asset demo",library_path=LIB,
      worker_assets=assets)
    assert m["validation"]["status"]=="ready_for_scene_assembly"
    assert m["validation"]["verified_asset_count"]==2
    assert all(x["asset_status"]=="verified" for x in m["worker_actor_requests"])


def test_asset_uri_without_verification_cannot_be_final_rendered():
    assets={"foreman":"project://actors/foreman.actor",
            "machine_operator":"project://actors/operator.actor"}
    m=build_cinematic_manifest(
      schedule={"schedule_id":"demo","status":"scheduled",
        "events":[ev("WORK","COL-01","Review work package")]},
      elements=[element()],project_name="Unverified asset demo",library_path=LIB,
      worker_assets=assets)
    assert m["validation"]["status"]=="scene_assembly_requires_review"
    state=__import__("aster_core.playback",fromlist=["evaluate_playback_state"]).evaluate_playback_state(m,0.5)
    assert state["render_gate"]["render_blocked_for_final_output"] is True
    assert state["renderable_workers"]==[]
    assert [x["role_id"] for x in state["active_workers"]]==["foreman"]


def test_o3de_scene_binding_requires_compiled_spawnable_and_verified_transform():
    schedule={"schedule_id":"demo","status":"scheduled",
      "events":[ev("WORK","COL-01","Review work package")]}
    missing=element(spawnable_asset_uri=None,spawnable_asset_verified=False,spawn_transform=None)
    m=build_cinematic_manifest(schedule=schedule,elements=[missing],project_name="No prefab",library_path=LIB)
    assert m["o3de_scene_binding"]["status"]=="element_spawnables_pending"
    assert "o3de_spawnable_binding_not_ready" in {x["code"] for x in m["validation"]["issues"]}
    invalid=element(spawn_transform={"translation_m":[0,0,0],
        "rotation_quaternion_xyzw":[0,0,0,2],"scale":[1,1,1],
        "verified":True,"coordinate_basis":"project_world"})
    with pytest.raises(ValueError,match="normalised"):
        build_cinematic_manifest(schedule=schedule,elements=[invalid],project_name="Bad transform",library_path=LIB)


def test_o3de_spawnable_binding_rejects_generic_glb_as_runtime_prefab():
    m=build_cinematic_manifest(
      schedule={"schedule_id":"demo","status":"scheduled","events":[ev("WORK","COL-01","Review work package")]},
      elements=[element(spawnable_asset_uri="project://column.glb")],
      project_name="GLB is not a spawnable",library_path=LIB)
    assert m["elements"][0]["spawnable_binding_status"]=="not_ready"
    assert m["o3de_scene_binding"]["spawnable_element_count"]==0


def test_spawnable_root_entity_index_must_be_explicitly_verified():
    m=build_cinematic_manifest(
      schedule={"schedule_id":"demo","status":"scheduled","events":[ev("WORK","COL-01","Review work package")]},
      elements=[element(spawnable_root_entity_index=None,spawnable_root_entity_index_verified=False)],
      project_name="Missing root index",library_path=LIB)
    assert m["elements"][0]["spawnable_binding_status"]=="not_ready"
    assert "o3de_spawnable_binding_not_ready" in {x["code"] for x in m["validation"]["issues"]}
