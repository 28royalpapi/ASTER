import json
from aster_core.four_d_pipeline_cli import main


def test_one_command_rebuilds_gantt_and_scene_from_same_resource_plan(tmp_path, monkeypatch):
    workflow = tmp_path / "workflow.json"
    workflow.write_text(json.dumps({
        "project": {"project_name": "Three-storey test house"},
        "schedule": {"schedule_id": "demo", "status": "scheduled", "events": [{
            "event_id": "MASON-01", "element_id": "WALL-01", "phase": "masonry",
            "action": "Lay blockwork masonry", "start_offset_hours": 0,
            "end_offset_hours": 8, "duration_hours": 8, "prerequisites": [],
            "resource_id": None, "schedule_status": "scheduled"
        }]}
    }))
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "project": {"storey_count": 3},
        "calendar": {"shift_hours": 8},
        "selected_methods": {"access_system": "tube_scaffold"},
        "crew_capacity": {"mason": 5},
        "activities": [{
            "event_id": "MASON-01", "quantity": 60, "unit": "m2",
            "method_family": "masonry_blockwork", "output_per_shift": 30
        }]
    }))
    elements = tmp_path / "elements.json"
    elements.write_text(json.dumps({"elements": [{
        "element_id": "WALL-01", "kind": "masonry_wall",
        "geometry_uri": "project://wall.glb", "geometry_status": "candidate",
        "geometry_asset_verified": False, "bounds_mm": [0,0,0,4000,200,3000],
        "source_references": ["A-101:p1"]
    }]}))
    output = tmp_path / "combined.json"
    monkeypatch.setattr("sys.argv", [
        "aster-rebuild-4d", "--workflow", str(workflow), "--plan", str(plan),
        "--elements", str(elements), "--output", str(output), "--at-hours", "1"
    ])
    # Scene assets/geometry are deliberately unverified, so export is produced
    # but final scene assembly remains correctly blocked.
    assert main() == 3
    result = json.loads(output.read_text())
    event = result["schedule"]["events"][0]
    assert event["crew_assignments"]["mason"] == 5
    assert event["duration_hours"] < 16
    actor = next(x for x in result["cinematic_scene"]["worker_actor_requests"]
                 if x["role_id"] == "mason")
    assert actor["headcount"] == 5
    assert actor["vest_colour"]["hex"] == "#1565C0"
    assert result["integration_contract"]["same_selected_resource_plan_drives_schedule_and_scene"] is True
    assert result["cinematic_scene"]["construction_events"][0]["shared_equipment"]
