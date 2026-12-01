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


def test_building_workflow_attaches_quantity_takeoff_and_selected_design_basis(tmp_path):
    config = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    config["printer_catalogue"] = str(ROOT / "data" / "printers" / "printer_profiles.json")
    for floor in config["building"]["floors"]:
        floor["floor_plan_dxf"] = str(ROOT / "examples" / "minimal_wall_plan.dxf")
    config["quantity_takeoff"] = {
        "concrete": [{
            "item_id": "foundation-concrete",
            "description": "Demonstration pad foundation concrete",
            "volume_m3": 1.0,
            "evidence_status": "estimated",
            "source_element_ids": ["pad-01"],
            "mix": {
                "ratio": {"cement": 1, "fine_aggregate": 2, "coarse_aggregate": 4},
                "dry_volume_factor": 1.54,
                "cement_bulk_density_kg_m3": 1440,
                "cement_bag_mass_kg": 50,
                "water_cement_ratio": 0.5,
                "wastage_percent": 0,
            },
        }],
        "reinforcement": [{
            "item_id": "pad-bottom-reinforcement",
            "bar_designation": "Y12",
            "bar_diameter_mm": 12,
            "spacing_mm": 200,
            "direction": "x",
            "effective_length_m": 2,
            "distribution_width_m": 2,
            "evidence_status": "calculated",
        }],
        "printed_material": {
            "item_id": "printed-walls",
            "use_print_plan_volume": True,
            "printer_profile_id": "cobod-bod2-standard",
            "qualification_reference": "trial-mix-report-2026-014",
            "wastage_percent": 5,
            "constituents_per_m3": [
                {"material_id": "binder", "quantity_per_m3": 450, "unit": "kg"},
                {"material_id": "graded-aggregate", "quantity_per_m3": 1250, "unit": "kg"}
            ]
        }
    }
    config["design_basis"] = {
        "jurisdiction": "Nigeria",
        "structural_standard_id": "BSEN1992-1-1:2004+A1:2014",
        "geotechnical_standard_id": "BSEN1997-1:2004+A1:2013",
        "concrete_specification_standard_ids": ["BS8500-1:2023"],
        "additive_quality_standard_ids": ["ISOASTM52939:2023"],
        "quantity_measurement_standard_id": "RICS-NRM2:2021",
    }
    path = tmp_path / "workflow-with-boq.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    result = build_local_4d_workflow(path)
    report = result.to_dict()
    assert result.quantity_takeoff is not None
    assert result.quantity_takeoff.status == "available"
    assert result.design_basis is not None
    assert result.design_basis.status == "selected_reference_only"
    assert result.design_basis.code_calculations_implemented is False
    assert report["quantity_takeoff"]["prices_included"] is False
    assert any(line["item_id"] == "printed-walls" for line in report["quantity_takeoff"]["lines"])
    assert any(item["material_id"] == "printed:binder" for item in report["quantity_takeoff"]["materials"])
    assert any("project jurisdiction" in item for item in result.design_basis.warnings)
