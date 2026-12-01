import json

import pytest

from aster_core.fourdbim_cli import main, schedule_from_build_result


def workflow_result():
    return {
        "project_id": "demo-project",
        "project_name": "Demo project",
        "schedule": {
            "schedule_id": "demo-project:4d",
            "status": "partially_scheduled",
            "issues": ["One event has unknown duration"],
            "makespan_hours": None,
            "events": [
                {
                    "event_id": "foundation:excavate",
                    "element_id": "foundation-01",
                    "phase": "earthworks",
                    "action": "Excavate foundation pit",
                    "start_offset_hours": 0.0,
                    "end_offset_hours": 5.0,
                    "duration_hours": 5.0,
                    "prerequisites": [],
                    "resource_id": "excavator-01",
                    "schedule_status": "scheduled",
                },
                {
                    "event_id": "foundation:inspect",
                    "element_id": "foundation-01",
                    "phase": "inspection",
                    "action": "Inspect founding level",
                    "start_offset_hours": 5.0,
                    "end_offset_hours": None,
                    "duration_hours": None,
                    "prerequisites": ["foundation:excavate"],
                    "resource_id": None,
                    "schedule_status": "duration_unknown",
                },
            ],
        },
    }


def test_reconstructs_serialized_build_schedule():
    schedule = schedule_from_build_result(workflow_result())
    assert schedule.schedule_id == "demo-project:4d"
    assert len(schedule.events) == 2
    assert schedule.events[1].duration_hours is None
    assert schedule.events[0].resource_id == "excavator-01"


def test_cli_exports_aster_build_json(tmp_path, capsys):
    workflow = tmp_path / "workflow.json"
    output = tmp_path / "4dbim-schedule.json"
    workflow.write_text(json.dumps(workflow_result()), encoding="utf-8")

    result = main([
        "--workflow", str(workflow),
        "--project-start", "2026-12-01",
        "--output", str(output),
    ])

    assert result == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["viewer_tasks"] == 1
    assert summary["aster_events_preserved"] == 2
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert exported["name"] == "Demo project"
    assert len(json.loads(exported["meta"]["asterEventDataJson"])) == 2


def test_schedule_parser_rejects_missing_schedule():
    with pytest.raises(ValueError, match="schedule object"):
        schedule_from_build_result({"project_id": "missing"})


def test_schedule_parser_rejects_non_object_events():
    raw = workflow_result()
    raw["schedule"]["events"] = ["not-an-event-object"]
    with pytest.raises(ValueError, match="event must be a JSON object"):
        schedule_from_build_result(raw)
