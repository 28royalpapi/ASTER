import json
from pathlib import Path
import pytest
from aster_core.resource_planning import replan_schedule_with_resources
from aster_core.resource_planning_cli import main

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "src/aster_core/data/resource_presets_v1.json"


def event(event_id, element_id="WALL-01", deps=()):
    return {"event_id":event_id,"element_id":element_id,"phase":"construction",
            "action":"Execute work package","start_offset_hours":0,"end_offset_hours":8,
            "duration_hours":8,"prerequisites":list(deps),"resource_id":None,
            "schedule_status":"scheduled"}


def plan_for(*activities, **updates):
    p={"project":{"storey_count":3},"calendar":{"shift_hours":8},
       "selected_methods":{"access_system":"tube_scaffold"},
       "activities":list(activities)}
    p.update(updates)
    return p


def test_mason_headcount_recalculates_duration_and_keeps_baseline_workers():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("MASON")]}
    activity={"event_id":"MASON","quantity":60,"unit":"m2",
              "method_family":"masonry_blockwork","output_per_shift":30}
    base=replan_schedule_with_resources(schedule=schedule,plan=plan_for(activity))
    larger=replan_schedule_with_resources(schedule=schedule,plan=plan_for(
        activity,crew_capacity={"mason":5}))
    b=base["schedule"]["events"][0]
    a=larger["schedule"]["events"][0]
    assert b["crew_assignments"]["mason"]==3
    assert a["crew_assignments"]["mason"]==5
    assert a["duration_hours"] < b["duration_hours"]
    assert a["method_id"]=="scaffold_manual"
    assert larger["resource_plan"]["economy_status"]=="cost_not_comparable_missing_project_rates"


def test_headpan_and_crane_skip_are_selectable_and_change_gantt():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("POUR","SLAB-01")]}
    headpan={"event_id":"POUR","quantity":20,"unit":"m3",
             "method_family":"concrete_vertical_transport","method_id":"mixer_headpan",
             "output_per_shift":10}
    crane={"event_id":"POUR","quantity":20,"unit":"m3",
           "method_family":"concrete_vertical_transport","method_id":"mixer_crane_skip",
           "output_per_shift":20}
    manual=replan_schedule_with_resources(schedule=schedule,plan=plan_for(headpan))
    mechanised=replan_schedule_with_resources(schedule=schedule,plan=plan_for(crane))
    assert manual["schedule"]["events"][0]["duration_hours"]==16
    assert mechanised["schedule"]["events"][0]["duration_hours"]==8
    assert mechanised["schedule"]["events"][0]["equipment_assignments"]["tower_crane"]==1
    assert "crane_operator" in mechanised["schedule"]["events"][0]["crew_assignments"]
    assert "tower_crane" in mechanised["schedule"]["events"][0]["machine_profile_ids"]


def test_shared_mixer_serialises_independent_pours():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("POUR-A","SLAB-A"),event("POUR-B","SLAB-B")]}
    activities=[
      {"event_id":x,"quantity":10,"unit":"m3","method_family":"concrete_vertical_transport",
       "method_id":"mixer_headpan","output_per_shift":10}
      for x in ("POUR-A","POUR-B")
    ]
    result=replan_schedule_with_resources(schedule=schedule,plan=plan_for(*activities))
    events={x["event_id"]:x for x in result["schedule"]["events"]}
    assert events["POUR-A"]["start_offset_hours"]==0
    assert events["POUR-B"]["start_offset_hours"]>=8


def test_project_scope_prevents_using_one_storey_lagos_benchmark_for_three_storeys():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("POUR")]}
    activity={"event_id":"POUR","quantity":20,"unit":"m3",
              "method_family":"concrete_vertical_transport","method_id":"mixer_headpan"}
    with pytest.raises(ValueError,match="outside the published benchmark scope"):
        replan_schedule_with_resources(schedule=schedule,plan=plan_for(activity))
    single_storey=plan_for(activity)
    single_storey["project"]["storey_count"]=1
    result=replan_schedule_with_resources(schedule=schedule,plan=single_storey)
    assert result["schedule"]["events"][0]["rate_basis"]=="published_field_benchmark"


def test_unknown_times_are_not_fabricated_and_dependent_event_stays_unknown():
    a=event("A")
    a["duration_hours"]=None
    b=event("B",deps=("A",))
    result=replan_schedule_with_resources(schedule={"schedule_id":"s","status":"partially_scheduled","events":[a,b]},
                                           plan=plan_for())
    by_id={x["event_id"]:x for x in result["schedule"]["events"]}
    assert by_id["A"]["end_offset_hours"] is None
    assert by_id["B"]["start_offset_hours"] is None
    assert result["schedule"]["makespan_hours"] is None


def test_equipment_capacity_override_zero_rejects_selected_crane():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("POUR")]}
    activity={"event_id":"POUR","quantity":20,"unit":"m3",
              "method_family":"concrete_vertical_transport","method_id":"mixer_crane_skip",
              "output_per_shift":20}
    with pytest.raises(ValueError,match="exceeds available capacity"):
        replan_schedule_with_resources(schedule=schedule,plan=plan_for(
            activity,equipment_capacity={"tower_crane":0}))


def test_cost_is_only_reported_when_all_used_role_and_machine_rates_exist():
    schedule={"schedule_id":"s","status":"scheduled","events":[event("POUR")]}
    activity={"event_id":"POUR","quantity":10,"unit":"m3",
              "method_family":"concrete_vertical_transport","method_id":"mixer_headpan",
              "output_per_shift":10}
    base=plan_for(activity)
    rates={"concrete_mixer_operator":100,"general_labourer":80,"concrete_finisher":100,
           "concrete_vibrator_operator":100,"foreman":150}
    with_cost=plan_for(activity,labour_cost_per_worker_shift=rates,
                       equipment_cost_per_shift={"site_concrete_mixer":200,"concrete_vibrator":50})
    result=replan_schedule_with_resources(schedule=schedule,plan=with_cost)
    assert result["resource_plan"]["cost_estimate"]["total"] is not None
    assert result["resource_plan"]["economy_status"]=="partial_direct_cost_comparison_only"
    without_machine_rate=plan_for(activity,labour_cost_per_worker_shift=rates,
                                  equipment_cost_per_shift={"site_concrete_mixer":200})
    result2=replan_schedule_with_resources(schedule=schedule,plan=without_machine_rate)
    assert result2["resource_plan"]["cost_estimate"]["total"] is None


def test_cli_writes_a_replanned_workflow(tmp_path,monkeypatch):
    workflow=tmp_path/"workflow.json"
    workflow.write_text(json.dumps({"project":{"project_name":"Three storeys"},
      "schedule":{"schedule_id":"s","status":"scheduled","events":[event("MASON")]}}))
    plan=tmp_path/"plan.json"
    plan.write_text(json.dumps(plan_for({"event_id":"MASON","quantity":30,"unit":"m2",
       "method_family":"masonry_blockwork","output_per_shift":30})))
    output=tmp_path/"replanned.json"
    monkeypatch.setattr("sys.argv",["aster-replan-4d","--workflow",str(workflow),
                                   "--plan",str(plan),"--output",str(output)])
    assert main()==0
    data=json.loads(output.read_text())
    assert data["schedule"]["events"][0]["method_id"]=="scaffold_manual"
    assert data["resource_plan"]["schema"]=="aster.resource-plan.result.v1"
