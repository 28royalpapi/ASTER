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
       "bounds_mm":[0,0,0,300,300,3000],"source_references":["S-201:p2"]}
    d.update(kw)
    return d

def test_rebar_manifest_roles_ppe_camera_and_frames():
    m=build_cinematic_manifest(schedule={"schedule_id":"demo","status":"scheduled",
      "events":[ev("REBAR","COL-01","Install reinforcement bars, links and ties")]},
      elements=[element()],project_name="Demo",library_path=LIB)
    clip=m["construction_events"][0]
    assert clip["visual_state"]=="ready" and clip["frame_range_exclusive"]==[0,86400]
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
