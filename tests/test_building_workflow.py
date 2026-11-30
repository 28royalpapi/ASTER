import json
from pathlib import Path

from aster_core.building_workflow import build_local_4d_workflow


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_CONFIG = ROOT / "examples" / "lagos_two_storey_workflow.json"


def test_local_dxf_to_two_storey_4d_workflow_links_wall_slab_and_printer():
    result = build_local_4d_workflow(EXAMPLE_CONFIG)

    assert result.project_id == "lagos-two-storey-demo"
    assert result.status == "concept_only"  # Missing site investigation remains explicit.
    assert len(result.floor_imports) == 2
    assert all(item.wall_count == 1 for item in result.floor_imports)
    assert len(result.print_plan.moves) == 240
    assert result.print_plan.status != "blocked"

    scheduled = {event.event_id: event for event in result.schedule.events}
    foundation_accept = "lagos-two-storey-demo:foundation:raft-mat:accept"
    ground_last = "lagos-two-storey-demo:print:ground:wall-0:layer:119"
    slab_first = "lagos-two-storey-demo:first:printed-ribbed-formwork:print_formwork"
    slab_last = "lagos-two-storey-demo:first:printed-ribbed-formwork:inspect_accept"
    upper_first = "lagos-two-storey-demo:print:first:wall-0:layer:0"

    assert foundation_accept in scheduled
    assert ground_last in scheduled
    assert slab_first in scheduled
    assert slab_last in scheduled
    assert upper_first in scheduled
    assert scheduled[ground_last].prerequisites
    assert foundation_accept in scheduled["lagos-two-storey-demo:print:ground:wall-0:layer:0"].prerequisites
    assert ground_last in scheduled[slab_first].prerequisites
    assert slab_last in scheduled[upper_first].prerequisites
    assert scheduled[upper_first].resource_id == "site-printer-01"
    assert result.schedule.status == "scheduled"
    assert result.schedule.makespan_hours is not None
    assert any(item.code == "geotechnical_data_missing" for item in result.site_issues)


def test_upper_floor_wall_waits_at_explicit_slab_selection_gate(tmp_path):
    config = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    config.pop("selected_slab_option_by_floor")
    config["printer_catalogue"] = str(ROOT / "data" / "printers" / "printer_profiles.json")
    for floor in config["building"]["floors"]:
        floor["floor_plan_dxf"] = str(ROOT / "examples" / "minimal_wall_plan.dxf")
    config["building"]["floors"][1]["slab_options"] = []
    config_path = tmp_path / "unselected-slab.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")

    result = build_local_4d_workflow(config_path)
    upper_first = next(
        event for event in result.schedule.events
        if event.event_id == "lagos-two-storey-demo:print:first:wall-0:layer:0"
    )
    gate = next(
        event for event in result.schedule.events
        if event.event_id == "lagos-two-storey-demo:first:supporting-slab-not-selected"
    )
    assert gate.duration_hours is None
    assert gate.event_id in upper_first.prerequisites
    assert result.schedule.status == "partially_scheduled"
    assert any("supporting slab" in issue for issue in result.issues)


def test_workflow_does_not_schedule_every_slab_alternative_simultaneously(tmp_path):
    config = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    config["building"]["floors"][1]["slab_options"].append({
        "option_id": "rc-two-way-solid",
        "slab_system": "Two-way solid reinforced concrete slab",
        "construction_method": "conventional_cast_in_place",
        "span_x_m": 4, "span_y_m": 4, "overall_depth_mm": 180,
        "printed_formwork": False, "reinforcement_layers": [],
        "structural_design_reference": None, "design_status": "concept_only"
    })
    config["printer_catalogue"] = str(ROOT / "data" / "printers" / "printer_profiles.json")
    for floor in config["building"]["floors"]:
        floor["floor_plan_dxf"] = str(ROOT / "examples" / "minimal_wall_plan.dxf")
    path = tmp_path / "two-options.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    result = build_local_4d_workflow(path)

    slab_events = [
        event for event in result.schedule.events
        if ":first:" in event.event_id and "inspect_accept" in event.event_id
    ]
    assert len(slab_events) == 1
    assert slab_events[0].event_id.endswith("printed-ribbed-formwork:inspect_accept")


def test_aster_build_cli_writes_local_4d_json_report(tmp_path):
    from aster_core.building_cli import main

    output = tmp_path / "local-4d-report.json"
    exit_code = main([
        "--config", str(EXAMPLE_CONFIG),
        "--output", str(output),
    ])
    assert exit_code == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["project_id"] == "lagos-two-storey-demo"
    assert report["status"] == "concept_only"
    assert report["schedule"]["status"] == "scheduled"
    assert report["print_plan"]["printer_profile_id"] == "cobod-bod2-standard"
    assert report["floor_imports"][0]["wall_count"] == 1
