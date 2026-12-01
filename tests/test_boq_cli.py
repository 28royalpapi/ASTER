import json

import pytest

from aster_core.boq_cli import main


def sample_workflow():
    return {
        "quantity_takeoff": {
            "status": "available",
            "prices_included": False,
            "currency": None,
            "lines": [{
                "item_id": "foundation-concrete",
                "work_section": "Concrete",
                "description": "Pad footing concrete",
                "quantity": 1.2,
                "unit": "m3",
                "measurement_basis": "3D model volume",
                "evidence_status": "calculated",
                "source_element_ids": ["F01"],
                "notes": [],
            }],
            "materials": [{
                "material_id": "cement:50kg",
                "description": "Cement (50 kg bags)",
                "quantity": 380,
                "unit": "kg",
                "procurement_quantity": 8,
                "procurement_unit": "bags",
                "basis": "ratio calculation",
                "evidence_status": "estimated",
                "source_item_ids": ["foundation-concrete"],
            }],
            "limitations": [],
        },
        "activity_material_links": [{
            "activity_id": "foundation:cast",
            "link_basis": "explicit_activity_id",
            "quantity_scope": "explicit_stage_allocations",
            "boq_item_ids": ["foundation-concrete"],
            "allocated_boq_quantities": [{
                "item_id": "foundation-concrete",
                "quantity": 0.6,
                "unit": "m3",
                "fraction": 0.5,
                "basis": "0.5 of BOQ item",
            }],
            "allocated_material_quantities": [{
                "material_id": "cement:50kg",
                "description": "Cement (50 kg bags)",
                "quantity": 190,
                "unit": "kg",
                "procurement_quantity": 4,
                "procurement_unit": "bags",
                "basis": "0.5 of source material",
            }],
        }],
    }


def test_exports_boq_json(tmp_path, capsys):
    workflow = tmp_path / "workflow.json"
    output = tmp_path / "boq.json"
    workflow.write_text(json.dumps(sample_workflow()), encoding="utf-8")
    assert main(["--workflow", str(workflow), "--output", str(output)]) == 0
    summary = json.loads(capsys.readouterr().out)
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert summary["boq_lines"] == 1
    assert summary["material_rows"] == 1
    assert summary["activity_links"] == 1
    assert exported["quantity_takeoff"]["prices_included"] is False
    assert exported["quantity_takeoff"]["materials"][0]["procurement_quantity"] == 8
    assert exported["activity_material_links"][0]["allocated_boq_quantities"][0]["quantity"] == 0.6


def test_exports_combined_boq_and_material_csv(tmp_path, capsys):
    workflow = tmp_path / "workflow.json"
    output = tmp_path / "boq.csv"
    workflow.write_text(json.dumps(sample_workflow()), encoding="utf-8")
    assert main(["--workflow", str(workflow), "--output", str(output)]) == 0
    csv_text = output.read_text(encoding="utf-8")
    assert "boq_work_item" in csv_text
    assert "material_requirement" in csv_text
    assert "foundation-concrete" in csv_text
    assert "cement:50kg" in csv_text
    assert "gantt_boq_allocation" in csv_text
    assert "gantt_material_allocation" in csv_text
    assert "foundation:cast" in csv_text
    assert "unit_rate" not in csv_text


def test_missing_takeoff_is_an_error(tmp_path):
    workflow = tmp_path / "workflow.json"
    workflow.write_text(json.dumps({"project_id": "no-boq"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["--workflow", str(workflow), "--output", str(tmp_path / "boq.json")])
